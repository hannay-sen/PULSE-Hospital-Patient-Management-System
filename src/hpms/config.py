"""Fixed configuration values (prices and opening hours are fixed in code per SP2 assumptions)."""
from decimal import Decimal
import os

# Outpatient consultation fee (BR-06).
CONSULTATION_FEE = Decimal("100.00")

# Appointments are fixed one-hour slots. A slot may start at OPEN_HOUR up to CLOSE_HOUR - 1.
OPEN_HOUR = 9
CLOSE_HOUR = 17

# Where the JSON snapshot is stored. Override with the HPMS_DATA environment variable.
DATA_FILE = os.environ.get("HPMS_DATA", os.path.join("data", "hpms_data.json"))
