"""Strict classification: only proven connectivity failures auto-restart."""
import re
from datetime import datetime


def adb_connection_failure(message):
    """Only explicit transport/daemon failures, never generic nonzero exits."""
    text=str(message or '').lower()
    return any(marker in text for marker in (
        'cannot connect to daemon', 'cannot connect to 127.0.0.1:5037',
        'device offline', 'device not found', 'no devices/emulators found',
        'connection reset by peer', 'closed connection',
        'system lacked sufficient buffer space',
    ))


def network_error_only(message):
    if str(message or '').startswith('ADB connection failure: '):
        return adb_connection_failure(message)
    return bool(re.fullmatch(r'(?:(?:device\.)?PhoneUnavailableError: |Phone transfer failed; backups retained: )?The previously verified Nothing phone is not connected\.',str(message or '')))


def fresh_worker_status(worker,started):
    try:return datetime.fromisoformat(worker.get('updated_utc',''))>=datetime.fromisoformat(started)
    except (TypeError,ValueError):return False


def retry_video_network_failure(worker):
    failures=[r.get('error') for r in worker.get('workers',[]) if r.get('status')=='attention_required' and r.get('error')]
    if not failures:failures=[worker.get('error')]
    return bool(failures) and all(network_error_only(message) for message in failures)
