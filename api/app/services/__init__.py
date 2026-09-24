"""Business logic layer.

Routers stay thin: they validate input, call a service, commit, and shape the
response. Services own the rules and never touch HTTP concerns.
"""
