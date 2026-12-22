"""Source-mode entry point for the standalone Core Viewer edition."""

from clinical_data_viewer.app import main
from clinical_data_viewer.edition import CORE_CAPABILITIES

if __name__ == "__main__":
    raise SystemExit(main(CORE_CAPABILITIES))
