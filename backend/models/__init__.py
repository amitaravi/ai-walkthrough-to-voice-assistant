# Import all models so they register with Base.metadata before Alembic runs.
from models.org import Organisation, User  # noqa: F401
from models.app import App  # noqa: F401
from models.video import Video, KBVersion  # noqa: F401
from models.kb_entry import KBEntry  # noqa: F401
from models.query import Query  # noqa: F401
