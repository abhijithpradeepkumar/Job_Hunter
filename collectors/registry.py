"""Source registry. To add a source: write a BaseCollector subclass, add it
to COLLECTORS, and add a config block under `sources:` in settings.yaml."""
from .pages import CareerPageCollector, RssCollector
from .sources import (AdzunaCollector, ArbeitnowCollector, AshbyCollector,
                      GreenhouseCollector, LeverCollector, RemotiveCollector,
                      WorkableCollector)

COLLECTORS = {c.name: c for c in (
    AdzunaCollector, ArbeitnowCollector, RemotiveCollector, GreenhouseCollector,
    LeverCollector, AshbyCollector, WorkableCollector, CareerPageCollector, RssCollector)}
