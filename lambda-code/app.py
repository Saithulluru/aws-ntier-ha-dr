import json
import pymysql
import os
import logging

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Use environment variables for sensitive information
RDS_HOST = os.environ.get('RDS_HOST')
DB_USER = os.environ.get('DB_USER')
DB_PASSWORD = os.environ.get('DB_PASSWORD')
DB_NAME = os.environ.get('DB_NAME')

# Keep the connection outside the handler to reuse it across warm starts
try:
    # Use 'connect_timeout' for better resilience
    conn = pymysql.connect(
        host=RDS_HOST,
        user=DB_USER,
        passwd=DB_PASSWORD,
        db=DB_NAME,
        connect_timeout=10,
        cursorclass=pymysql.cursors.DictCursor # Use DictCursor for easier data handling
    )
except pymysql.MySQLError as e:
    logger.error("ERROR: Unexpected error: Could not connect to MySQL instance.")
    logger.error(e)
    # Re-raise the exception so Lambda knows the initialization failed
    raise

def lambda_handler(event, context):
    """
    Handles the API Gateway event, parses the data, and inserts it into RDS MySQL.
    """
    # Log the event for debugging (optional, be careful with sensitive data)
    # logger.info("Received event: " + json.dumps(event))

    # Ensure this is a POST request and has a body if you are inserting data
    if event['httpMethod'] != 'POST':
        return {
            'statusCode': 405,
            'body': json.dumps({'message': 'Method Not Allowed'})
        }

    try:
        # Parse the JSON body from the API Gateway event
        request_body = json.loads(event['body'])
        # Extract data fields. Adjust these field names to match your incoming data structure
        name = request_body.get('name')
        email = request_body.get('email')

        if not name or not email:
            return {
                'statusCode': 400,
                'body': json.dumps({'message': 'Missing name or email in request body'})
            }

        # Perform the database insertion
        with conn.cursor() as cur:
            # Secure way to insert data using parameterized queries
            sql = "INSERT INTO users (name, email) VALUES (%s, %s)"
            cur.execute(sql, (name, email))
            conn.commit()
            logger.info("Data inserted successfully")

        # Return a success response
        return {
            'statusCode': 200,
            # Enable CORS for your S3 website to access this endpoint
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*' # Change '*' to your S3 website domain
            },
            'body': json.dumps({'message': 'Data successfully added to the database', 'data': {'name': name, 'email': email}})
        }

    except json.JSONDecodeError as e:
        logger.error(f"JSON decoding error: {e}")
        return {
            'statusCode': 400,
            'body': json.dumps({'message': 'Invalid JSON format in request body'})
        }
    except pymysql.MySQLError as e:
        logger.error(f"Database error: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps({'message': 'Internal server error during database operation'})
        }
    except Exception as e:
        logger.error(f"An unexpected error occurred: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps({'message': 'An unexpected error occurred'})
        }

