import os
from dotenv import load_dotenv
from neo4j import GraphDatabase, TrustCustomCAs, exceptions
import certifi


def test_neo4j_connection():
    """
    A minimal script to test the Neo4j Aura connection and credentials.
    """
    load_dotenv()

    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")

    if not all([uri, username, password]):
        print("❌ Error: NEO4J_URI, NEO4J_USERNAME, and NEO4J_PASSWORD must be set in your .env file.")
        return

    print(f"Attempting to connect to {uri} with user '{username}'...")

    driver = None
    try:
        driver = GraphDatabase.driver(
            uri,
            auth=(username, password),
            encrypted=True,
            trusted_certificates=TrustCustomCAs(certifi.where())
        )

        with driver.session() as session:
            result = session.run("RETURN 1")
            print(
                f"✅ Success! Connected to Neo4j and executed a query. Result: {result.single()[0]}")

    except exceptions.AuthError as e:
        print(f"❌ Connection Failed: {e}")
        print("\n🤔 This is an authentication failure. Please double-check:")
        print("1. The NEO4J_PASSWORD in your .env file is an exact copy from the Aura console.")
        print("2. If you recently reset the password, ensure the .env file is saved with the new one.")
    except Exception as e:
        print(f"❌ An unexpected error occurred: {e}")
    finally:
        if driver:
            driver.close()
            print("Connection closed.")


if __name__ == "__main__":
    test_neo4j_connection()
