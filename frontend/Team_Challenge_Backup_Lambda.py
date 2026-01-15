import json
import random

def lambda_handler(event, context):
    # 1. Setup default values in case data is missing
    city = "Unknown City"
    state = "Unknown State"
    country = "Unknown Country"
    
    # 2. Try to parse the incoming data from the Website
    try:
        if 'body' in event and event['body']:
            body_data = json.loads(event['body'])
            city = body_data.get('city', city)
            state = body_data.get('state', state)
            country = body_data.get('country', country)
            print(f"Received Check-in from: {city}, {state}, {country}")
    except Exception as e:
        print(f"Error parsing data: {e}")

    # 3. MOCK DATABASE RESPONSE
    # Since we have no DB yet, we will just generate a fake visitor number
    # When the DB is ready, we will replace this line with a SQL query.
    visitor_count = random.randint(100, 500) 

    # 4. Return the result to the website
    return {
        'statusCode': 200,
        'headers': {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Access-Control-Allow-Methods': 'OPTIONS,POST,GET'
        },
        'body': json.dumps({
            'message': 'Success',
            'visitor_count': visitor_count,
            'location_received': f"{city}, {state}"
        })
    }