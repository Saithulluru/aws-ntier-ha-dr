lambda resource : 
AWSTemplateFormatVersion: "2010-09-09"
Description: Lambda that inserts API Gateway request into MySQL RDS (hardcoded creds for testing)

Parameters:
  LambdaFunctionName:
    Type: String
    Default: visitor-insert-lambda

  DB_HOST:
    Type: String
    Default: rdslab-mysql-db.cf2a4aqmaacc.us-east-2.rds.amazonaws.com

  DB_NAME:
    Type: String
    Default: rdslabdb

  DB_USER:
    Type: String
    Default: dbadmin

  DB_PASSWORD:
    Type: String
    NoEcho: true
    Default: "ChangeMe123!"

Resources:
  # Security group for Lambda (RDS SG should allow inbound 3306 from this SG)
  LambdaSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: Security group for Lambda that connects to RDS
      VpcId: !ImportValue VpcId

  LambdaExecutionRole:
    Type: AWS::IAM::Role
    Properties:
      RoleName: !Sub "${LambdaFunctionName}-role"
      AssumeRolePolicyDocument:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Principal:
              Service: lambda.amazonaws.com
            Action: "sts:AssumeRole"
      ManagedPolicyArns:
        # Logs
        - arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
        # VPC networking (ENI attach, etc.)
        - arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole

  VisitorInsertLambda:
    Type: AWS::Lambda::Function
    Properties:
      FunctionName: !Ref LambdaFunctionName
      Runtime: python3.12
      Handler: index.lambda_handler
      Role: !GetAtt LambdaExecutionRole.Arn
      Timeout: 30
      MemorySize: 256
      Environment:
        Variables:
          DB_HOST: !Ref DB_HOST
          DB_NAME: !Ref DB_NAME
          DB_USER: !Ref DB_USER
          DB_PASS: !Ref DB_PASSWORD
      Layers:
        # mysql-connector for python3.12 (same layer you used)
        - !Sub "arn:aws:lambda:${AWS::Region}:770693421928:layer:Klayers-p312-mysql-connector-python:9"
      VpcConfig:
        SubnetIds:
          - !ImportValue PrivateSubnet1Id
          - !ImportValue PrivateSubnet2Id
        SecurityGroupIds:
          - !Ref LambdaSecurityGroup
      Code:
        ZipFile: |
          import os, json
          import mysql.connector

          def _get_source_ip(event: dict) -> str:
              # HTTP API v2 format
              return (event.get("requestContext", {})
                          .get("http", {})
                          .get("sourceIp", "")) or "Unknown"

          def lambda_handler(event, context):
              db_host = os.environ["DB_HOST"]
              db_name = os.environ["DB_NAME"]
              db_user = os.environ["DB_USER"]
              db_pass = os.environ["DB_PASS"]

              body_raw = event.get("body") or "{}"
              try:
                  body = json.loads(body_raw)
              except Exception:
                  body = {}

              city = body.get("city", "Unknown")
              state = body.get("state", "Unknown")
              country = body.get("country", "Unknown")
              ip_addr = _get_source_ip(event)

              try:
                  conn = mysql.connector.connect(
                      host=db_host,
                      user=db_user,
                      password=db_pass,
                      database=db_name,
                      connect_timeout=10
                  )
                  cur = conn.cursor()
                  cur.execute(
                      "INSERT INTO VISITOR_LOG (IP_ADDRESS, CITY_NAME, STATE, COUNTRY) VALUES (%s, %s, %s, %s)",
                      (ip_addr, city, state, country)
                  )
                  conn.commit()
                  inserted_id = cur.lastrowid
                  cur.close()
                  conn.close()

                  return {
                      "statusCode": 200,
                      "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                      "body": json.dumps({"message": "I
