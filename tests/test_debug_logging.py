"""Per-zone debug logging should work without global logger configuration."""

from custom_components.dimmer_lighting.const import DEBUG_LOGGER


def test_debug_logger_emits_info_records(caplog) -> None:
    """The dedicated logger permits INFO messages when root is more restrictive."""
    message = "per-zone debug logging test"

    DEBUG_LOGGER.info(message)

    assert any(
        record.name == DEBUG_LOGGER.name and record.getMessage() == message
        for record in caplog.records
    )
