"""Signals: things that happen, for whoever cares to listen.

`wave_loaded` is sent after a new survey month is fully loaded, weighted
and summarised. The importer doesn't need to know what else reacts to new
data (today: alerts for watched brands; tomorrow perhaps emails or cache
warming), so it just announces it and listeners connect in apps.py.
"""

from django.dispatch import Signal

# Sent with: wave (the Wave that was loaded).
wave_loaded = Signal()
