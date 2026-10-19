"""Explicit scheduling policy; preparing a proposal does not activate it."""
from compression_workflow import cpu_only_row


def cpu_retry_candidate(receipt):
    if receipt.get('cpu_retry_after_gpu_refusal'):
        return receipt.get('status') in ('paused_backup_retained','error_backup_retained','pending_phone_transfer')
    return (receipt.get('status') in {
        'skipped_quality_screen_after_all_encoders','skipped_full_encode_quality_mismatch',
        'skipped_no_size_quality_combination','skipped_preflight_time_budget'}
        and not any(str(attempt.get('encoder','')).startswith('x265') for attempt in receipt.get('attempts',[])))


def resource_settings(config):
    """Expose actual encoder capabilities; WebP/JPEG photo encoding uses CPU."""
    if 'resources' in config:return validate_resources(config['resources'])
    return {'nvenc':'videos' if 'nvenc' in config.get('preferred_encoders',['nvenc','amf']) else 'off',
            'amf':'videos' if 'amf' in config.get('preferred_encoders',['nvenc','amf']) else 'off',
            'cpu':'both' if config.get('cpu_video_enabled',False) else 'photos'}


def validate_resources(value):
    if not isinstance(value,dict) or set(value)!={'nvenc','amf','cpu'}:
        raise ValueError('Specify nvenc, amf and cpu assignments')
    if any(value[key] not in ('videos','off') for key in ('nvenc','amf')):
        raise ValueError('GPU photo encoding is unavailable for the WebP/JPEG preservation pipeline')
    if value['cpu'] not in ('photos','videos','both','off'):
        raise ValueError('Invalid CPU assignment')
    return dict(value)


def configure_resources(config,value):
    resources=validate_resources(value)
    return {**config,'enabled':True,'resources':resources,
            'preferred_encoders':[key for key in ('nvenc','amf') if resources[key]=='videos'],
            'cpu_video_enabled':resources['cpu'] in ('videos','both'),
            'photos_enabled':resources['cpu'] in ('photos','both')}


def video_enabled(config):
    resources=resource_settings(config)
    return any(resources[key]=='videos' for key in ('nvenc','amf')) or resources['cpu'] in ('videos','both')


def plan_video_work(pending,cache,available,config,assign,backlog):
    if config.get('cpu_video_enabled',True):
        return backlog(assign(pending,cache,available),pending),[]
    if not available:
        raise RuntimeError('GPU-only video mode requested, but no GPU encoder is available')
    deferred=[row for row in pending if row.get('cpu_retry_only') or cpu_only_row(row,cache)]
    excluded={row['path'] for row in deferred}
    lanes=assign([r for r in pending if r['path'] not in excluded],cache,available,cpu_small_limit=0)
    lanes.pop('cpu',None)
    return lanes,deferred


def permitted_video_encoders(gpus,lane,dolby,cpu_allowed=True):
    encoders=(['x265'] if dolby else [*gpus,'x265']) if cpu_allowed else ([] if dolby else list(gpus))
    preferred='x265' if lane=='cpu' else lane
    if preferred in encoders:encoders=[preferred,*[e for e in encoders if e!=preferred]]
    return encoders
