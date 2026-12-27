"""Verify the HR40145 reset and its retry boundaries."""

import asyncio
import logging
from unittest.mock import AsyncMock, call

import pytest
from modbus_connection import ModbusError, ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import Trovis557x, TrovisWriteAccessError


@pytest.mark.parametrize("timeouts", [1, 2, 3])
async def test_plain_unit_keeps_reset_retries(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    timeouts: int,
) -> None:
    """Plain units still have three attempts to reset and verify access."""
    await trovis.async_enable_writing()
    write = AsyncMock()
    timeout = ModbusTimeoutError("readback")
    read = AsyncMock(side_effect=[timeout] * timeouts + [[0]])
    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(unit, "read_holding_registers", read)

    if timeouts == 3:
        with pytest.raises(TrovisWriteAccessError) as exc:
            await trovis.async_disable_writing()
        assert str(exc.value) == "Could not reset TROVIS write access after 3 attempts"
        assert exc.value.__cause__ is timeout
    else:
        await trovis.async_disable_writing()

    attempts = min(timeouts + 1, 3)
    assert write.await_args_list == [call(144, 0)] * attempts
    assert read.await_args_list == [call(144, 1)] * attempts
    assert trovis.writing_enabled is False


@pytest.mark.parametrize("lost_ack", [False, True])
async def test_no_reset_replay_after_readback_timeout(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    lost_ack: bool,
) -> None:
    """The unit already exhausted its own readback attempts."""
    monkeypatch.setattr(unit, "trovis_retries_read_timeouts", True, raising=False)
    await trovis.async_enable_writing()
    write = AsyncMock(side_effect=ModbusTimeoutError() if lost_ack else None)
    timeout = ModbusTimeoutError("readback")
    read = AsyncMock(side_effect=timeout)
    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(unit, "read_holding_registers", read)

    with pytest.raises(TrovisWriteAccessError) as exc:
        await trovis.async_disable_writing()

    write.assert_awaited_once_with(144, 0)
    read.assert_awaited_once_with(144, 1)
    assert (
        str(exc.value)
        == "Could not verify TROVIS write access while trying to reset it"
    )
    assert exc.value.__cause__ is timeout
    assert trovis.writing_enabled is False


@pytest.mark.parametrize("responses", [([0],), ([1], [0])])
async def test_reset_after_lost_ack_uses_readback(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    responses: tuple[list[int], ...],
) -> None:
    """A confirmed reset is final. A confirmed mismatch still allows a retry."""
    monkeypatch.setattr(unit, "trovis_retries_read_timeouts", True, raising=False)
    await trovis.async_enable_writing()
    write = AsyncMock(side_effect=[ModbusTimeoutError(), None])
    read = AsyncMock(side_effect=responses)
    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(unit, "read_holding_registers", read)

    await trovis.async_disable_writing()

    assert write.await_args_list == [call(144, 0)] * len(responses)
    assert read.await_args_list == [call(144, 1)] * len(responses)
    assert trovis.writing_enabled is False


async def test_enable_still_retries_after_readback_timeout(
    trovis: Trovis557x, unit: MockModbusUnit, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An enable operation keeps its original retry policy."""
    monkeypatch.setattr(unit, "trovis_retries_read_timeouts", True, raising=False)
    read = AsyncMock(side_effect=[ModbusTimeoutError(), [1]])
    monkeypatch.setattr(unit, "read_holding_registers", read)

    await trovis.async_enable_writing()

    assert read.await_count == 2
    assert trovis.writing_enabled is True


async def test_local_access_revoked_before_reset_io(
    trovis: Trovis557x, unit: MockModbusUnit, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Local permission must not stay on while a controller reset is pending."""
    await trovis.async_enable_writing()
    started = asyncio.Event()

    async def stalled_reset(address: int, value: int) -> None:
        started.set()
        await asyncio.Future()

    monkeypatch.setattr(unit, "write_register", stalled_reset)
    task = asyncio.create_task(trovis.async_disable_writing())
    try:
        await asyncio.wait_for(started.wait(), 1)
        assert not trovis.writing_enabled
        # Neither an enable nor a duplicate reset should reach the unit.
        write = AsyncMock()
        monkeypatch.setattr(unit, "write_register", write)
        with pytest.raises(TrovisWriteAccessError, match="reset in progress"):
            await trovis.async_enable_writing()
        with pytest.raises(TrovisWriteAccessError, match="reset in progress"):
            await trovis.async_disable_writing()
        write.assert_not_awaited()
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not trovis.writing_enabled
    await trovis.async_enable_writing()
    assert trovis.writing_enabled


@pytest.mark.parametrize("failure", [TrovisWriteAccessError, asyncio.CancelledError])
async def test_failed_reenable_drops_previous_permission(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    failure: type[BaseException],
) -> None:
    await trovis.async_enable_writing()
    write = AsyncMock(
        side_effect=ModbusError if failure is TrovisWriteAccessError else failure
    )
    monkeypatch.setattr(unit, "write_register", write)
    with pytest.raises(failure):
        await trovis.async_enable_writing()
    write.assert_awaited_once()
    assert not trovis.writing_enabled


async def test_local_revoke_skips_io_and_preserves_explicit_reset(
    trovis: Trovis557x, unit: MockModbusUnit, monkeypatch: pytest.MonkeyPatch
) -> None:
    await trovis.async_enable_writing()
    with monkeypatch.context() as patch:
        write = AsyncMock()
        read = AsyncMock()
        patch.setattr(unit, "write_register", write)
        patch.setattr(unit, "read_holding_registers", read)
        trovis.revoke_local_writing()
        assert not trovis.writing_enabled
        write.assert_not_called()
        read.assert_not_called()

    assert await trovis.async_read_writing_enabled()
    await trovis.async_disable_writing()
    assert not await trovis.async_read_writing_enabled()


@pytest.mark.parametrize("local_only", [False, True])
async def test_late_enable_cannot_restore_revoked_permission(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    local_only: bool,
) -> None:
    """A delayed positive readback predating OFF cannot reopen the local gate."""
    original = unit.read_holding_registers

    async def delayed_read(address: int, count: int) -> list[int]:
        result = await original(address, count)
        monkeypatch.setattr(unit, "read_holding_registers", original)
        if local_only:
            trovis.revoke_local_writing()
        else:
            await trovis.async_disable_writing()
        return result

    monkeypatch.setattr(unit, "read_holding_registers", delayed_read)
    with pytest.raises(TrovisWriteAccessError):
        await trovis.async_enable_writing()
    assert not trovis.writing_enabled


async def test_reset_mismatch_does_not_log_access_value(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = AsyncMock(return_value=[54321])
    monkeypatch.setattr(unit, "read_holding_registers", read)
    with caplog.at_level(logging.DEBUG, logger="trovis_modbus.data_model"):
        with pytest.raises(TrovisWriteAccessError):
            await trovis.async_disable_writing()
    assert "readback mismatch" in caplog.text
    assert "54321" not in caplog.text


@pytest.mark.parametrize("lost_readback", [False, True])
async def test_superseded_enable_cannot_reopen_after_verified_reset(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    lost_readback: bool,
) -> None:
    """A late negative read or timeout must never cause a new enable attempt."""
    original = unit.read_holding_registers
    writes = AsyncMock(wraps=unit.write_register)
    monkeypatch.setattr(unit, "write_register", writes)

    async def delayed_read(address: int, count: int) -> list[int]:
        monkeypatch.setattr(unit, "read_holding_registers", original)
        await trovis.async_disable_writing()
        if lost_readback:
            raise ModbusTimeoutError
        return await original(address, count)

    monkeypatch.setattr(unit, "read_holding_registers", delayed_read)
    with pytest.raises(TrovisWriteAccessError, match="superseded"):
        await trovis.async_enable_writing()
    assert not trovis.writing_enabled
    assert not await trovis.async_read_writing_enabled()
    assert writes.await_count == 2
