# Hail Storm Report

A web application that provides historical hail storm data for any U.S. address using the NOAA Storm Events Database.

## Features

- **Address Lookup**: Enter any U.S. address to find historical hail events
- **Dual Radius Search**: Shows hail events within 1 mile and 3 miles of the location
- **10-Year History**: Covers the last 10 years of NOAA recorded hail events
- **Minimum Threshold**: Reports hail events with diameter ≥ 0.5 inches
- **Beautiful UI**: Storm-themed interface with real-time visual feedback

## Data Source

This application uses data from the [NOAA Storm Events Database](https://www.ncei.noaa.gov/stormevents/), which contains records of significant weather events across the United States.

## Installation

1. Create a virtual environment (recommended):
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Run the application:
   ```bash
   python app.py
   ```

4. Open your browser to `http://localhost:5000`

## Usage

1. Enter a U.S. address in the search box
2. Click "Search Hail History" or press Enter
3. The first search may take longer as it downloads NOAA data (cached for 24 hours)
4. View results showing:
   - Date of each hail event
   - Maximum hail size within 1 mile
   - Maximum hail size within 3 miles

## Report Format

Results are displayed as:
```
DATE: MM/DD/YYYY - HAIL SIZE WITHIN 1 MILE - HAIL SIZE WITHIN 3 MILES
```

Hail sizes are color-coded by severity:
- **Yellow**: 0.5" - 0.99" (Pea to Marble size)
- **Orange**: 1.0" - 1.74" (Quarter to Golf ball size)
- **Red**: 1.75" - 2.49" (Golf ball to Tennis ball size)
- **Dark Red**: 2.5"+ (Tennis ball or larger)

## Technical Details

- **Backend**: Python Flask
- **Geocoding**: Geopy with Nominatim (OpenStreetMap)
- **Data**: NOAA Storm Events bulk CSV files
- **Distance Calculation**: Haversine formula for great-circle distance

## Notes

- NOAA data is typically available ~75-90 days after the end of each month
- Location accuracy depends on NOAA's recorded coordinates
- Some events may have approximate locations based on city references

