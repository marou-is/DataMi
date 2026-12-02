from .api import APIConnector, APIObject
from .base import Connector
from .files import FileConnector

__all__ = ["Connector", "FileConnector", "APIConnector", "APIObject"]

# SQLConnector is deliberately not imported here — it requires SQLAlchemy,
# which not every install needs (file-only or API-only users shouldn't be
# forced to install it). Import it directly: `from discovery.connectors.sql import SQLConnector`
