import argparse
import os
import tempfile
from pathlib import Path
import httpx
import pandas as pd
from pydantic import BaseModel, Field, TypeAdapter


# DEFAULT FILE PATHS

DEFAULT_OUTPUT = Path(__file__).parent / "data" / "dataset_injuries.csv"
MOCK_API_URL = "https://gist.githubusercontent.com/PabloProst/620f529f23b7a85b2e642ddde5382e67/raw/955e16599e88685c96f50d6112c300728bdc5433/mock_injuries.json"


# MODEL FOR INGESTION

class SourceInjury(BaseModel):
    Season: str = Field(min_length=1)
    Injury: str = Field(min_length=1)
    Days: int = Field(ge=0)
    Games_missed: int = Field(alias="Games missed", ge=0)
    injury_from_parsed: str
    injury_until_parsed: str
    player_name: str = Field(min_length=1)
    player_age: int = Field(ge=0)
    player_position: str = Field(min_length=1)
    club: str = Field(min_length=1)
    league: str = Field(min_length=1)


# FETCH AND VALIDATE DATA

def fetch_data(client: httpx.Client, url: str) -> list[dict]:
    response = client.get(url)
    response.raise_for_status()
    data = response.json()
    
    adapter = TypeAdapter(list[SourceInjury])
    valid_records = adapter.validate_python(data)
    
    return [record.model_dump(by_alias=True) for record in valid_records]


# SAVE TO CSV ATOMICALLY

def publish_csv(rows: list[dict], output: Path = DEFAULT_OUTPUT) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    
    try:
        # CREATE DATAFRAME
        
        df = pd.DataFrame(rows)
        df.insert(0, "id", range(1, len(df) + 1))
        
        # CREATE TEMP FILE
        
        handle, temp_filename = tempfile.mkstemp(dir=output.parent, suffix=".tmp.csv", text=True)
        os.close(handle)
        temp_path = Path(temp_filename)
        
        # SAVE AND REPLACE
        
        df.to_csv(temp_path, index=False)
        os.replace(temp_path, output)
        
    finally:
        # CLEAN TEMP FILE
        
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


# MAIN EXECUTION

if __name__ == "__main__":
    
    # SETUP ARGUMENTS
    
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=MOCK_API_URL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    try:
        # HTTP REQUEST
        
        with httpx.Client(timeout=httpx.Timeout(10.0, connect=3.0)) as client:
            records = fetch_data(client, args.url)
            
        # PUBLISH DATA
        
        publish_csv(records, args.output)
        print(f"SUCCESS: {len(records)} RECORDS SAVED")
        
    except Exception as e:
        # HANDLE ERRORS
        
        print(f"ERROR: {e}")
        exit(1)