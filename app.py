import os
import io
import gzip
import requests
import pandas as pd
from datetime import datetime, timedelta
from math import radians, cos, sin, asin, sqrt
from flask import Flask, render_template, request, jsonify
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut

app = Flask(__name__)

# Cache for hail data
HAIL_DATA_CACHE = None
CACHE_TIMESTAMP = None
CACHE_DURATION = timedelta(hours=24)

def haversine(lat1, lon1, lat2, lon2):
    """Calculate the great circle distance in miles between two points on earth."""
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    miles = 3956 * c  # Earth radius in miles
    return miles

def geocode_address(address):
    """Convert address to latitude and longitude."""
    geolocator = Nominatim(user_agent="hailreport_app")
    try:
        location = geolocator.geocode(address, timeout=10)
        if location:
            return location.latitude, location.longitude, location.address
        return None, None, None
    except GeocoderTimedOut:
        return None, None, None

def download_noaa_hail_data():
    """Download NOAA Storm Events data for the last 10 years."""
    global HAIL_DATA_CACHE, CACHE_TIMESTAMP
    
    # Check cache
    if HAIL_DATA_CACHE is not None and CACHE_TIMESTAMP is not None:
        if datetime.now() - CACHE_TIMESTAMP < CACHE_DURATION:
            return HAIL_DATA_CACHE
    
    all_data = []
    current_year = datetime.now().year
    start_year = current_year - 10
    
    # NOAA Storm Events bulk data URL pattern
    base_url = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
    
    for year in range(start_year, current_year + 1):
        try:
            # Try to get the details file for this year
            # NOAA uses format: StormEvents_details-ftp_v1.0_dYYYY_c*.csv.gz
            list_url = f"{base_url}"
            
            # First, get the file listing to find the correct filename
            response = requests.get(list_url, timeout=30)
            if response.status_code == 200:
                # Parse directory listing to find files for this year
                import re
                pattern = rf'StormEvents_details-ftp_v1\.0_d{year}_c\d+\.csv\.gz'
                matches = re.findall(pattern, response.text)
                
                if matches:
                    # Get the most recent file for this year
                    filename = sorted(matches)[-1]
                    file_url = f"{base_url}{filename}"
                    
                    print(f"Downloading {filename}...")
                    file_response = requests.get(file_url, timeout=120)
                    
                    if file_response.status_code == 200:
                        # Decompress and read CSV
                        compressed = io.BytesIO(file_response.content)
                        with gzip.open(compressed, 'rt', encoding='latin-1') as f:
                            df = pd.read_csv(f, low_memory=False)
                        
                        # Filter for hail events only
                        if 'EVENT_TYPE' in df.columns:
                            hail_df = df[df['EVENT_TYPE'].str.upper() == 'HAIL'].copy()
                            
                            # Keep only needed columns
                            cols_needed = ['BEGIN_DATE_TIME', 'END_DATE_TIME', 'STATE', 
                                         'BEGIN_LAT', 'BEGIN_LON', 'END_LAT', 'END_LON',
                                         'MAGNITUDE', 'MAGNITUDE_TYPE', 'CZ_NAME']
                            
                            available_cols = [c for c in cols_needed if c in hail_df.columns]
                            hail_df = hail_df[available_cols]
                            
                            all_data.append(hail_df)
                            print(f"  Found {len(hail_df)} hail events for {year}")
        except Exception as e:
            print(f"Error downloading data for {year}: {e}")
            continue
    
    if all_data:
        combined = pd.concat(all_data, ignore_index=True)
        
        # Clean up the data
        combined['BEGIN_DATE_TIME'] = pd.to_datetime(combined['BEGIN_DATE_TIME'], errors='coerce')
        combined['MAGNITUDE'] = pd.to_numeric(combined['MAGNITUDE'], errors='coerce')
        
        # Use BEGIN_LAT/LON, fall back to END_LAT/LON if missing
        combined['LAT'] = combined['BEGIN_LAT'].fillna(combined.get('END_LAT', pd.NA))
        combined['LON'] = combined['BEGIN_LON'].fillna(combined.get('END_LON', pd.NA))
        
        # Remove rows without valid coordinates or magnitude
        combined = combined.dropna(subset=['LAT', 'LON', 'MAGNITUDE', 'BEGIN_DATE_TIME'])
        
        # Filter magnitude >= 0.5 inches
        combined = combined[combined['MAGNITUDE'] >= 0.5]
        
        HAIL_DATA_CACHE = combined
        CACHE_TIMESTAMP = datetime.now()
        
        print(f"Total hail events loaded: {len(combined)}")
        return combined
    
    return pd.DataFrame()

def find_hail_events(lat, lon, hail_df, radius_miles):
    """Find all hail events within a given radius of a point."""
    events = []
    
    for _, row in hail_df.iterrows():
        try:
            distance = haversine(lat, lon, row['LAT'], row['LON'])
            if distance <= radius_miles:
                events.append({
                    'date': row['BEGIN_DATE_TIME'],
                    'magnitude': row['MAGNITUDE'],
                    'distance': distance,
                    'state': row.get('STATE', ''),
                    'location': row.get('CZ_NAME', '')
                })
        except:
            continue
    
    return events

def generate_hail_report(lat, lon, hail_df):
    """Generate hail report for a location."""
    # Find events within 1 mile and 3 miles
    events_1mi = find_hail_events(lat, lon, hail_df, 1.0)
    events_3mi = find_hail_events(lat, lon, hail_df, 3.0)
    
    # Group by date
    date_report = {}
    
    for event in events_3mi:
        date_str = event['date'].strftime('%m/%d/%Y')
        if date_str not in date_report:
            date_report[date_str] = {
                'date': event['date'],
                'date_str': date_str,
                'within_1mi': None,
                'within_3mi': event['magnitude']
            }
        else:
            if event['magnitude'] > date_report[date_str]['within_3mi']:
                date_report[date_str]['within_3mi'] = event['magnitude']
    
    for event in events_1mi:
        date_str = event['date'].strftime('%m/%d/%Y')
        if date_str in date_report:
            if date_report[date_str]['within_1mi'] is None:
                date_report[date_str]['within_1mi'] = event['magnitude']
            elif event['magnitude'] > date_report[date_str]['within_1mi']:
                date_report[date_str]['within_1mi'] = event['magnitude']
    
    # Sort by date (newest first)
    sorted_report = sorted(date_report.values(), key=lambda x: x['date'], reverse=True)
    
    # Format output
    results = []
    for entry in sorted_report:
        hail_1mi = f"{entry['within_1mi']:.2f}\"" if entry['within_1mi'] else "None"
        hail_3mi = f"{entry['within_3mi']:.2f}\"" if entry['within_3mi'] else "None"
        
        results.append({
            'date': entry['date_str'],
            'hail_1mi': hail_1mi,
            'hail_3mi': hail_3mi,
            'formatted': f"DATE: {entry['date_str']} - HAIL SIZE WITHIN 1 MILE: {hail_1mi} - HAIL SIZE WITHIN 3 MILES: {hail_3mi}"
        })
    
    return results

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/search', methods=['POST'])
def search():
    data = request.get_json()
    address = data.get('address', '').strip()
    
    if not address:
        return jsonify({'error': 'Please enter an address'}), 400
    
    # Geocode the address
    lat, lon, formatted_address = geocode_address(address)
    
    if lat is None or lon is None:
        return jsonify({'error': 'Could not find the address. Please try a more specific address.'}), 400
    
    # Download/get cached NOAA data
    try:
        hail_df = download_noaa_hail_data()
        
        if hail_df.empty:
            return jsonify({
                'error': 'Unable to load NOAA hail data. Please try again later.'
            }), 500
        
        # Generate report
        report = generate_hail_report(lat, lon, hail_df)
        
        return jsonify({
            'success': True,
            'address': formatted_address,
            'coordinates': {'lat': lat, 'lon': lon},
            'total_events': len(report),
            'report': report
        })
        
    except Exception as e:
        return jsonify({'error': f'Error processing request: {str(e)}'}), 500

@app.route('/status')
def status():
    """Check data loading status."""
    return jsonify({
        'data_loaded': HAIL_DATA_CACHE is not None,
        'cache_timestamp': CACHE_TIMESTAMP.isoformat() if CACHE_TIMESTAMP else None,
        'total_records': len(HAIL_DATA_CACHE) if HAIL_DATA_CACHE is not None else 0
    })

if __name__ == '__main__':
    app.run(debug=True, port=5000)

