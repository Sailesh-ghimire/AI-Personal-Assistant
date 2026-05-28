"""MadMax plugin package.

Each module in this package may define a `setup()` function that calls
`actions.register(name, handler)` to wire one or more action handlers. The
loader in `actions.py` discovers and runs them at import time.

To add a new capability, drop a new `.py` here. No edits to core required.
"""
