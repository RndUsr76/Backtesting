import urllib.request
import urllib.parse
import json

def test_api():
    base_url = "http://localhost:5000/api"
    
    try:
        # 1. Get latest trades
        with urllib.request.urlopen(f"{base_url}/results/latest/trades") as response:
            trades = json.loads(response.read())
            
        if not trades:
            print("No trades found.")
            return
            
        trade = trades[0]
        filename = trade.get('data_file', 'DAX1M_Clean_250000.csv')
        start_time = "2016-01-05 08:50:00"
        
        print(f"Testing range for {filename} at {start_time}")
        
        # 2. Call data range
        params = urllib.parse.urlencode({
            "filename": filename,
            "start": start_time,
            "padding": 60
        })
        
        with urllib.request.urlopen(f"{base_url}/data/range?{params}") as response:
            data = json.loads(response.read())
            
        print(f"Status: 200")
        print(f"Bars returned: {len(data)}")
        if data:
            print(f"First bar: {data[0]}")
            if 'error' in data:
                print(f"Data contains error: {data['error']}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_api()
