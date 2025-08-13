import psycopg2
from config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD

def execute_sql_query(sql_query):
    """
    Connects to PostgreSQL, runs a query, and returns results as a list of dicts.
    Returns an error string if execution fails.
    """
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        rows = cursor.fetchall()
        colnames = [desc[0] for desc in cursor.description]
        result = [dict(zip(colnames, row)) for row in rows]
        cursor.close()
        conn.close()
        return result
    except Exception as e:
        return str(e)
import psycopg2
from config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD

def execute_sql_query(sql_query):
    """
    Runs a SQL query against the configured PostgreSQL database
    and returns results as a list of dicts.
    Returns an error string if execution fails.
    """
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        rows = cursor.fetchall()
        colnames = [desc[0] for desc in cursor.description]
        result = [dict(zip(colnames, row)) for row in rows]

        cursor.close()
        conn.close()

        return result
    except Exception as e:
        # Returning string instead of raising so the route can show an error message
        return str(e)
