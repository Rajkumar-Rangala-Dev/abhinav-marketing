"""Scheduled jobs, each runnable as `python -m app.jobs.<name>`.

These exist so a platform scheduler (Render cron, a systemd timer, Task
Scheduler) can run housekeeping without an HTTP request and without an admin
token. The equivalent admin endpoints stay available for running a job by hand.
"""
