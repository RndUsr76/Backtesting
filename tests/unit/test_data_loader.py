import pytest
import pandas as pd
import os
from src.engine.data_loader import DataLoader

def test_data_loader_valid_csv(tmp_path):
    csv_content = """Datetime,Open,High,Low,Close,Volume
2017-09-01 09:00,46.599,46.6,46.51,46.599,77670.0005
2017-09-01 09:01,46.61,46.697,46.53,46.697,237279.9963
"""
    file_path = tmp_path / "test.csv"
    file_path.write_text(csv_content)
    
    loader = DataLoader(str(file_path))
    df = loader.load()
    
    assert len(df) == 2
    assert "Datetime" in df.columns
    assert str(df["Datetime"].dtype).startswith("datetime64")
    assert df["Close"].iloc[0] == 46.599

def test_data_loader_missing_col(tmp_path):
    csv_content = "Datetime,Open,High,Low,Volume\n2017-09-01 09:00,46,47,45,100"
    file_path = tmp_path / "missing.csv"
    file_path.write_text(csv_content)
    
    loader = DataLoader(str(file_path))
    with pytest.raises(ValueError, match="Missing required column: Close"):
        loader.load()

def test_data_loader_invalid_datetime(tmp_path):
    csv_content = "Datetime,Open,High,Low,Close,Volume\ninvalid,46,47,45,46,100"
    file_path = tmp_path / "invalid_dt.csv"
    file_path.write_text(csv_content)
    
    loader = DataLoader(str(file_path))
    with pytest.raises(ValueError):
        loader.load()
