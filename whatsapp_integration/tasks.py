"""Task entry points for future background worker integration."""


def process_webhook_payload(payload):
    from .webhooks import process_webhook_payload as process

    return process(payload)
