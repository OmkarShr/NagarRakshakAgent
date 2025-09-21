import json
import datetime
import os

# Define the path to the database file
DB_FILE = os.path.join(os.path.dirname(__file__), '..', 'data', 'fir_database.json')

def get_next_fir_number() -> str:
    """
    Generates the next sequential FIR number based on the existing database.
    Format: NR-YYYY-NNNNN
    """
    year = datetime.datetime.now().year
    prefix = f"NR-{year}-"

    try:
        with open(DB_FILE, 'r') as f:
            content = f.read()
            if not content:
                # If the file is empty, start with the first number
                return f"{prefix}00001"
            db = json.loads(content)
    except (FileNotFoundError, json.JSONDecodeError):
        # If the file doesn't exist or is invalid, start with an empty db
        db = {}

    if not db:
        return f"{prefix}00001"

    # Find the highest number for the current year
    max_num = 0
    for key in db.keys():
        if key.startswith(prefix):
            try:
                num = int(key.split('-')[-1])
                if num > max_num:
                    max_num = num
            except (ValueError, IndexError):
                # Ignore malformed keys
                continue

    next_num = max_num + 1
    return f"{prefix}{next_num:05d}"

def save_fir(fir_data: dict) -> dict:
    """
    Saves a new FIR to the database and returns the complete record.

    Args:
        fir_data: A dictionary containing the FIR details.

    Returns:
        The complete FIR data including the new FIR number and timestamp.
    """
    fir_number = get_next_fir_number()
    fir_data['fir_number'] = fir_number
    fir_data['created_at'] = datetime.datetime.now().isoformat()

    try:
        with open(DB_FILE, 'r') as f:
            content = f.read()
            db = json.loads(content) if content else {}
    except (FileNotFoundError, json.JSONDecodeError):
        db = {}

    db[fir_number] = fir_data

    with open(DB_FILE, 'w') as f:
        json.dump(db, f, indent=4)

    return fir_data