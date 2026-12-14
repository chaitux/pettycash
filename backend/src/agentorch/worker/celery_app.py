from celery import Celery

from agentorch.settings import get_settings

settings = get_settings()

celery = Celery("agentorch", broker=settings.broker_url, include=["agentorch.worker.tasks"])
celery.conf.update(
    task_acks_late=True,  # a crashed worker's task is redelivered; checkpoints make that safe
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "agentorch.worker.tasks.start_run": {"queue": "runs"},
        "agentorch.worker.tasks.resume_run": {"queue": "resume"},
        "agentorch.worker.tasks.maintenance": {"queue": "maintenance"},
    },
    beat_schedule={
        "maintenance": {"task": "agentorch.worker.tasks.maintenance", "schedule": 60.0},
    },
)
