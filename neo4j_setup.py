# Neo4j Schema & MCP Server Setup for Shopping Agent
# This sets up the graph database schema and MCP server for artist/product discovery

from neo4j import GraphDatabase, TrustCustomCAs
from typing import Dict, List, Any, Optional
import json
from dataclasses import dataclass
from dotenv import load_dotenv
import os
import certifi
from datetime import datetime, date, timedelta

# =============================================================================
# SCHEMA DEFINITION
# =============================================================================

# Core Node Labels
NODE_LABELS = {
    'Customer': ['customer_id', 'name', 'location', 'preferences', 'joined_date'],
    'Artist': ['artist_id', 'name', 'bio', 'specialty', 'years_experience', 'instagram', 'website'],
    'Product': ['product_id', 'name', 'description', 'price', 'dimensions', 'in_stock', 'created_date'],
    'Style': ['style_id', 'name', 'description', 'characteristics'],
    'Material': ['material_id', 'name', 'properties', 'source_type', 'sustainability_rating'],
    'Technique': ['technique_id', 'name', 'description', 'difficulty_level', 'tradition_origin'],
    'City': ['city_id', 'name', 'state', 'country', 'art_scene_vibe'],
    'Event': ['event_id', 'name', 'type', 'date', 'description'],
    'Cooperative': ['coop_id', 'name', 'location', 'founded_date', 'member_count']
}

# Relationship Types with Properties
RELATIONSHIP_TYPES = {
    # Customer relationships
    'LOVES': {'strength': 'float', 'discovered_date': 'date', 'purchase_history': 'int'},
    'INTERESTED_IN': {'level': 'float', 'duration': 'string', 'source': 'string', 'response': 'string'},
    'PURCHASED': {'date': 'date', 'price': 'float', 'satisfaction': 'float'},
    'ATTENDED': {'date': 'date', 'engagement_level': 'float'},

    # Artist relationships
    'CREATES': {'frequency': 'string', 'signature_piece': 'boolean', 'time_to_create': 'string'},
    'LIVES_IN': {'since': 'date', 'studio_location': 'string', 'community_involvement': 'float'},
    'USES': {'frequency': 'string', 'mastery_level': 'float', 'signature_use': 'boolean'},
    'PRACTICES': {'years_experience': 'int', 'teaching': 'boolean', 'innovation_level': 'float'},
    'INFLUENCED_BY': {'influence_type': 'string', 'strength': 'float', 'time_period': 'string'},
    'COLLABORATES_WITH': {'project_type': 'string', 'frequency': 'string', 'relationship_strength': 'float'},
    'LEARNED_FROM': {'learning_type': 'string', 'time_period': 'string', 'skill_area': 'string'},

    # Product relationships
    'EMBODIES': {'prominence': 'float', 'uniqueness': 'float', 'market_appeal': 'float'},
    'MADE_WITH': {'percentage': 'float', 'quality_grade': 'string', 'source_story': 'string'},
    'SIMILAR_TO': {'similarity_score': 'float', 'similarity_type': 'string', 'customer_validated': 'boolean'},

    # Curation relationships
    'CURATED_BY': {'selection_reason': 'string', 'confidence': 'float', 'customer_response': 'float'},
    'FEATURED_IN': {'prominence': 'string', 'date_featured': 'date', 'customer_engagement': 'float'},
    'DISCOVERED': {'discovery_date': 'date', 'discovery_method': 'string', 'initial_impression': 'string'},
    'SPECIALIZES_IN': {'expertise_level': 'float', 'years_focus': 'int', 'recognition': 'string'},

    # Geographic/Community relationships
    'CULTURAL_EXCHANGE': {'exchange_type': 'string', 'strength': 'float', 'art_movement': 'string'},
    'HOSTS': {'capacity': 'int', 'frequency': 'string', 'community_impact': 'float'},
    'MEMBER_OF': {'join_date': 'date', 'role': 'string', 'contribution_level': 'float'}
}

# =============================================================================
# MOCK DATA GENERATION
# =============================================================================


def generate_mock_data():
    """Generate realistic mock data for testing"""

    # Cities with art scene vibes
    cities = [
        {'city_id': 'la', 'name': 'Los Angeles', 'state': 'CA',
            'country': 'USA', 'art_scene_vibe': 'eclectic_experimental'},
        {'city_id': 'portland', 'name': 'Portland', 'state': 'OR',
            'country': 'USA', 'art_scene_vibe': 'sustainable_craft'},
        {'city_id': 'austin', 'name': 'Austin', 'state': 'TX',
            'country': 'USA', 'art_scene_vibe': 'folk_contemporary'},
        {'city_id': 'brooklyn', 'name': 'Brooklyn', 'state': 'NY',
            'country': 'USA', 'art_scene_vibe': 'urban_innovative'}
    ]

    # Artists with realistic profiles
    artists = [
        {
            'artist_id': 'maria_santos', 'name': 'Maria Santos',
            'bio': 'Ceramicist exploring organic forms and earth-tone glazes',
            'specialty': 'Functional ceramics', 'years_experience': 8,
            'instagram': '@mariasantosceramics', 'city': 'la'
        },
        {
            'artist_id': 'david_chen', 'name': 'David Chen',
            'bio': 'Sculptor creating modern interpretations of traditional Asian pottery',
            'specialty': 'Sculptural ceramics', 'years_experience': 12,
            'instagram': '@davidchenart', 'city': 'la'
        },
        {
            'artist_id': 'sarah_kim', 'name': 'Sarah Kim',
            'bio': 'Botanical skincare creator using locally foraged ingredients',
            'specialty': 'Natural skincare', 'years_experience': 5,
            'instagram': '@sarahkimskincare', 'city': 'la'
        },
        {
            'artist_id': 'elena_rodriguez', 'name': 'Elena Rodriguez',
            'bio': 'Textile artist weaving stories through sustainable fibers',
            'specialty': 'Sustainable textiles', 'years_experience': 15,
            'instagram': '@elenaweaves', 'city': 'portland'
        }
    ]

    # Products with detailed descriptions
    products = [
        {
            'product_id': 'ceramic_bowl_001', 'name': 'Earth Tone Serving Bowl',
            'description': 'Hand-thrown ceramic bowl with natural glaze variations',
            'price': 85.0, 'dimensions': '8" diameter, 3" height',
            'in_stock': True, 'artist': 'maria_santos'
        },
        {
            'product_id': 'sculpture_vessel_001', 'name': 'Modern Zen Vessel',
            'description': 'Contemporary sculptural vessel inspired by Japanese tea ceremony',
            'price': 145.0, 'dimensions': '6" diameter, 8" height',
            'in_stock': True, 'artist': 'david_chen'
        },
        {
            'product_id': 'face_serum_001', 'name': 'Botanical Renewal Serum',
            'description': 'Anti-aging serum with locally foraged botanicals',
            'price': 68.0, 'dimensions': '1oz bottle',
            'in_stock': True, 'artist': 'sarah_kim'
        }
    ]

    # Styles and their characteristics
    styles = [
        {'style_id': 'organic_minimalism', 'name': 'Organic Minimalism',
         'description': 'Clean lines with natural, imperfect textures',
         'characteristics': ['earth_tones', 'asymmetrical', 'handmade_feel']},
        {'style_id': 'modern_zen', 'name': 'Modern Zen',
         'description': 'Contemporary interpretation of Japanese aesthetics',
         'characteristics': ['balanced', 'serene', 'functional_beauty']},
        {'style_id': 'botanical_luxury', 'name': 'Botanical Luxury',
         'description': 'High-end natural products with artisanal quality',
         'characteristics': ['sustainable', 'premium', 'wellness_focused']}
    ]

    # Materials with properties
    materials = [
        {'material_id': 'local_clay', 'name': 'Local California Clay',
         'properties': ['iron_rich', 'plastic', 'sustainable'], 'source_type': 'regional',
         'sustainability_rating': 9.2},
        {'material_id': 'organic_botanicals', 'name': 'Foraged Botanical Extracts',
         'properties': ['antioxidant_rich', 'locally_sourced', 'wildcrafted'], 'source_type': 'foraged',
         'sustainability_rating': 9.8},
        {'material_id': 'recycled_cotton', 'name': 'Recycled Organic Cotton',
         'properties': ['soft', 'durable', 'eco_friendly'], 'source_type': 'recycled',
         'sustainability_rating': 8.7}
    ]

    # Curators
    curators = [
        {'curator_id': 'connie', 'name': 'Connie',
         'bio': "With 25 years of merchandising expertise, Connie has an incredible eye for authentic, handcrafted pieces that tell stories.",
         'philosophy': "Every piece should have a story and connect people to the maker's creative journey."}
    ]

    # Customers with preferences and journey data
    customers = [
        {'customer_id': 'customer_001', 'name': 'Alice Wonderland',
         'location': 'San Francisco', 'preferences': ['organic_minimalism', 'sustainable'],
         'joined_date': date(2023, 1, 15)},
        {'customer_id': 'customer_002', 'name': 'Bob The Builder',
         'location': 'Los Angeles', 'preferences': ['modern_zen', 'functional'],
         'joined_date': date(2023, 3, 1)}
    ]

    # Customer interactions with products
    customer_interactions = [
        {'customer_id': 'customer_001', 'product_id': 'ceramic_bowl_001', 'type': 'LOVES',
            'weight': 0.9, 'response': 'Absolutely stunning, perfect for my home!'},
        {'customer_id': 'customer_001', 'product_id': 'sculpture_vessel_001', 'type': 'INTERESTED_IN',
            'weight': 0.6, 'response': 'Intriguing design, but not quite my style.'},
        # This purchase intentionally has no 'response' to allow the review tool to be demonstrated.
        {'customer_id': 'customer_001', 'product_id': 'face_serum_001', 'type': 'PURCHASED',
            'purchase_date': date.today() - timedelta(days=7), 'price': 68.0, 'satisfaction': None},
        {'customer_id': 'customer_002', 'product_id': 'sculpture_vessel_001', 'type': 'LOVES',
            'weight': 0.95, 'response': 'The craftsmanship is exceptional, a true masterpiece!'},
        {'customer_id': 'customer_002', 'product_id': 'ceramic_bowl_001', 'type': 'INTERESTED_IN',
            'weight': 0.4, 'response': 'Nice, but a bit too rustic for my taste.'}
    ]

    return {
        'cities': cities,
        'artists': artists,
        'products': products,
        'styles': styles,
        'materials': materials,
        'curators': curators,
        'customers': customers,
        'customer_interactions': customer_interactions
    }

# =============================================================================
# NEO4J DATABASE SETUP
# =============================================================================


class ArtisanGraphDB:
    def __init__(self, uri: str, username: str, password: str):
        # The secure way to handle TLS verification is to point the driver to a
        # trusted certificate bundle. The `certifi` package provides this.
        # This replaces the insecure `verify=False` diagnostic flag.
        self.driver = GraphDatabase.driver(
            uri,
            auth=(username, password),
            # When using a non `+s` URI, we must explicitly enable encryption
            # and provide the certificate authority bundle.
            encrypted=True,
            trusted_certificates=TrustCustomCAs(certifi.where())
        )

    def close(self):
        self.driver.close()

    def create_constraints(self):
        """Create uniqueness constraints for key node properties"""
        constraints = [
            "CREATE CONSTRAINT artist_id_unique IF NOT EXISTS FOR (a:Artist) REQUIRE a.artist_id IS UNIQUE",
            "CREATE CONSTRAINT product_id_unique IF NOT EXISTS FOR (p:Product) REQUIRE p.product_id IS UNIQUE",
            "CREATE CONSTRAINT customer_id_unique IF NOT EXISTS FOR (c:Customer) REQUIRE c.customer_id IS UNIQUE",
            "CREATE CONSTRAINT city_id_unique IF NOT EXISTS FOR (city:City) REQUIRE city.city_id IS UNIQUE",
            "CREATE CONSTRAINT style_id_unique IF NOT EXISTS FOR (s:Style) REQUIRE s.style_id IS UNIQUE",
            "CREATE CONSTRAINT material_id_unique IF NOT EXISTS FOR (m:Material) REQUIRE m.material_id IS UNIQUE"
        ]

        with self.driver.session() as session:
            for constraint in constraints:
                try:
                    session.run(constraint)
                    print(f"✓ Constraint created: {constraint.split()[2]}")
                except Exception as e:
                    print(f"Constraint may already exist: {e}")

    def load_mock_data(self):
        """Load mock data into the graph"""
        mock_data = generate_mock_data()

        with self.driver.session() as session:
            # Use UNWIND for efficient bulk loading
            # Clear existing data
            session.run("MATCH (n) DETACH DELETE n")
            print("✓ Cleared existing data")

            # Load nodes
            session.run("UNWIND $curators as curator CREATE (c:Curator) SET c = curator",
                        curators=mock_data['curators'])
            session.run("UNWIND $cities as city CREATE (c:City) SET c = city",
                        cities=mock_data['cities'])
            session.run(
                "UNWIND $styles as style CREATE (s:Style) SET s = style", styles=mock_data['styles'])
            session.run("UNWIND $materials as material CREATE (m:Material) SET m = material",
                        materials=mock_data['materials'])
            session.run("""
                UNWIND $artists as artist
                MERGE (a:Artist {artist_id: artist.artist_id})
                SET a += apoc.map.removeKeys(artist, ['city'])
            """, artists=mock_data['artists'])
            session.run("""
                UNWIND $products as product
                MERGE (p:Product {product_id: product.product_id})
                SET p += apoc.map.removeKeys(product, ['artist']), p.created_date = date()
            """, products=mock_data['products'])
            session.run("UNWIND $customers as customer CREATE (c:Customer) SET c = customer",
                        customers=mock_data['customers'])

            print("✓ Loaded nodes")

            # Load relationships
            session.run("""
                UNWIND $artists as artist_data
                MATCH (a:Artist {artist_id: artist_data.artist_id})
                MATCH (c:City {city_id: artist_data.city})
                MERGE (a)-[r:LIVES_IN]->(c)
                SET r = {since: date('2020-01-01'), studio_location: 'downtown', community_involvement: 8.5}
            """, artists=mock_data['artists'])
            session.run("""
                UNWIND $products as product_data
                MATCH (p:Product {product_id: product_data.product_id})
                MATCH (a:Artist {artist_id: product_data.artist})
                MERGE (a)-[r:CREATES]->(p)
                SET r = {frequency: 'regularly', signature_piece: true, time_to_create: '2-3 weeks'}
            """, products=mock_data['products'])

            # Load customer interaction relationships
            session.run("""
                UNWIND $interactions as interaction
                MATCH (c:Customer {customer_id: interaction.customer_id})
                MATCH (p:Product {product_id: interaction.product_id})
                WITH c, p, interaction
                WHERE interaction.type = 'LOVES'
                MERGE (c)-[r:LOVES]->(p)
                SET r = {strength: interaction.weight, discovered_date: date(), response: interaction.response}
            """, interactions=mock_data['customer_interactions'])
            session.run("""
                UNWIND $interactions as interaction
                MATCH (c:Customer {customer_id: interaction.customer_id})
                MATCH (p:Product {product_id: interaction.product_id})
                WITH c, p, interaction
                WHERE interaction.type = 'INTERESTED_IN'
                MERGE (c)-[r:INTERESTED_IN]->(p)
                SET r = {level: interaction.weight, duration: 'short', source: 'website', response: interaction.response}
            """, interactions=mock_data['customer_interactions'])
            session.run("""
                UNWIND $interactions as interaction
                MATCH (c:Customer {customer_id: interaction.customer_id})
                MATCH (p:Product {product_id: interaction.product_id})
                WITH c, p, interaction
                WHERE interaction.type = 'PURCHASED'
                MERGE (c)-[r:PURCHASED]->(p)
                SET r.date = interaction.purchase_date,
                    r.price = interaction.price,
                    r.satisfaction = interaction.satisfaction
            """, interactions=mock_data['customer_interactions'])

            print("✓ Loaded base relationships")

            # Create curated and story-driven relationships
            session.run("""
                // Match all nodes needed for relationships first to avoid WITH clause issues
                MATCH (connie:Curator {curator_id: 'connie'})
                MATCH (maria:Artist {artist_id: 'maria_santos'})
                MATCH (david:Artist {artist_id: 'david_chen'})
                MATCH (sarah:Artist {artist_id: 'sarah_kim'})
                MATCH (organic:Style {style_id: 'organic_minimalism'})
                MATCH (zen:Style {style_id: 'modern_zen'})
                MATCH (clay:Material {material_id: 'local_clay'})
                MATCH (bowl:Product {product_id: 'ceramic_bowl_001'})

                // --- Create Curation Relationships ---
                MERGE (maria)-[r1:CURATED_BY]->(connie)
                SET r1 = {
                    selection_reason: 'Perfect earth-tone aesthetic that resonates with customers seeking authentic handmade pieces',
                    confidence: 0.95,
                    customer_response: 0.9
                }
                MERGE (david)-[r2:CURATED_BY]->(connie)
                SET r2 = {
                    selection_reason: 'Modern interpretation of traditional techniques appeals to contemporary collectors',
                    confidence: 0.9,
                    customer_response: 0.85
                }
                MERGE (sarah)-[r3:CURATED_BY]->(connie)
                SET r3 = {
                    selection_reason: 'Local sustainable skincare fills gap in authentic beauty market',
                    confidence: 0.88,
                    customer_response: 0.92
                }

                // --- Create Discovery Relationships ---
                MERGE (connie)-[d1:DISCOVERED]->(maria)
                SET d1 = {
                    discovery_date: date('2023-03-15'),
                    discovery_method: 'local_art_fair',
                    initial_impression: 'Immediately drawn to organic glazing technique and sustainable practices'
                }
                MERGE (connie)-[d2:DISCOVERED]->(david)
                SET d2 = {
                    discovery_date: date('2022-11-20'),
                    discovery_method: 'artist_referral',
                    initial_impression: 'Beautiful balance of traditional and contemporary aesthetics'
                }

                // --- Create Specialization Relationships ---
                MERGE (connie)-[s1:SPECIALIZES_IN]->(organic)
                SET s1 = {
                    expertise_level: 0.95,
                    years_focus: 10,
                    recognition: 'Known for discovering emerging organic ceramic artists'
                }
                MERGE (connie)-[s2:SPECIALIZES_IN]->(zen)
                SET s2 = {
                    expertise_level: 0.85,
                    years_focus: 8,
                    recognition: 'Excellent eye for contemporary interpretations of traditional craft'
                }

                // --- Create Artist & Product Relationships ---
                // Maria's work is influenced by organic minimalism
                MERGE (maria)-[r_influence_maria:INFLUENCED_BY]->(organic)
                SET r_influence_maria = {
                    influence_type: 'aesthetic_philosophy',
                    strength: 0.9,
                    time_period: 'current'
                }
                // David's work is influenced by modern zen
                MERGE (david)-[r_influence_david:INFLUENCED_BY]->(zen)
                SET r_influence_david = {
                    influence_type: 'cultural_heritage',
                    strength: 0.95,
                    time_period: 'lifelong'
                }
                // Maria uses local clay
                MERGE (maria)-[r_uses:USES]->(clay)
                SET r_uses = {
                    frequency: 'daily',
                    mastery_level: 0.9,
                    signature_use: true
                }
                // Maria and David collaborate
                MERGE (maria)-[r_collab:COLLABORATES_WITH]->(david)
                SET r_collab = {
                    project_type: 'ceramic_show',
                    frequency: 'annually',
                    relationship_strength: 0.8
                }
                // The bowl embodies organic minimalism
                MERGE (bowl)-[r_embodies:EMBODIES]->(organic)
                SET r_embodies = {
                    prominence: 0.9,
                    uniqueness: 0.8,
                    market_appeal: 0.85
                }
            """)

        print("✓ Mock data loaded successfully!")

# =============================================================================
# MCP SERVER QUERY FUNCTIONS
# =============================================================================


class ArtisanQueryEngine:
    def __init__(self, db: ArtisanGraphDB):
        self.db = db

    def find_similar_artists(self, artist_id: str, limit: int = 5) -> List[Dict]:
        """Find artists with similar styles, locations, or influences"""
        with self.db.driver.session() as session:
            result = session.run("""
                MATCH (target:Artist {artist_id: $artist_id})
                MATCH (target)-[:LIVES_IN]->(city:City)<-[:LIVES_IN]-(similar:Artist)
                WHERE similar.artist_id <> target.artist_id
                
                OPTIONAL MATCH (target)-[:INFLUENCED_BY]->(style:Style)<-[:INFLUENCED_BY]-(similar)
                OPTIONAL MATCH (target)-[:USES]->(material:Material)<-[:USES]-(similar)
                OPTIONAL MATCH (target)-[:COLLABORATES_WITH]-(similar)
                
                RETURN similar.artist_id as artist_id, similar.name as name, 
                       similar.bio as bio, similar.specialty as specialty,
                       city.name as city,
                       COUNT(DISTINCT style) as shared_styles,
                       COUNT(DISTINCT material) as shared_materials
                ORDER BY shared_styles DESC, shared_materials DESC
                LIMIT $limit
            """, artist_id=artist_id, limit=limit)

            return [dict(record) for record in result]

    def discover_by_aesthetic(self, style_preferences: List[str], city_preference: str = None) -> List[Dict]:
        """Find artists and products matching aesthetic preferences"""
        with self.db.driver.session() as session:
            city_filter = "AND city.city_id = $city" if city_preference else ""

            result = session.run(f"""
                MATCH (style:Style)
                WHERE ANY(pref IN $preferences WHERE style.name CONTAINS pref OR style.characteristics CONTAINS pref)
                
                MATCH (artist:Artist)-[:INFLUENCED_BY]->(style)
                MATCH (artist)-[:LIVES_IN]->(city:City)
                {city_filter}
                
                MATCH (artist)-[:CREATES]->(product:Product)
                
                RETURN artist.artist_id as artist_id, artist.name as artist_name,
                       artist.bio as bio, city.name as city,
                       COLLECT({{
                           product_id: product.product_id,
                           name: product.name,
                           price: product.price,
                           in_stock: product.in_stock
                       }}) as products,
                       COLLECT(DISTINCT style.name) as matching_styles
                ORDER BY SIZE(matching_styles) DESC
            """, preferences=style_preferences, city=city_preference)

            return [dict(record) for record in result]

    def get_artist_story(self, artist_id: str) -> Dict:
        """Get comprehensive artist information with connections"""
        with self.db.driver.session() as session:
            result = session.run("""
                MATCH (artist:Artist {artist_id: $artist_id})
                MATCH (artist)-[:LIVES_IN]->(city:City)
                
                OPTIONAL MATCH (artist)-[:INFLUENCED_BY]->(style:Style)
                OPTIONAL MATCH (artist)-[:USES]->(material:Material)
                OPTIONAL MATCH (artist)-[:COLLABORATES_WITH]-(collaborator:Artist)
                OPTIONAL MATCH (artist)-[:CREATES]->(product:Product)
                
                RETURN artist.artist_id as artist_id, artist.name as name,
                       artist.bio as bio, artist.specialty as specialty,
                       artist.years_experience as years_experience,
                       artist.instagram as instagram,
                       city.name as city, city.art_scene_vibe as scene_vibe,
                       COLLECT(DISTINCT style.name) as influenced_by_styles,
                       COLLECT(DISTINCT material.name) as uses_materials,
                       COLLECT(DISTINCT collaborator.name) as collaborators,
                       COLLECT(DISTINCT {
                           product_id: product.product_id,
                           name: product.name,
                           description: product.description,
                           price: product.price,
                           in_stock: product.in_stock
                       }) as products
            """, artist_id=artist_id)

            record = result.single()
            return dict(record) if record else {}

    def get_curator_story(self, curator_id: str) -> Dict:
        """Get information about a curator."""
        with self.db.driver.session() as session:
            result = session.run("""
                MATCH (c:Curator {curator_id: $curator_id})
                OPTIONAL MATCH (c)-[s:SPECIALIZES_IN]->(style:Style)
                RETURN c.name as name, c.philosophy as philosophy,
                       collect(DISTINCT style.name) as specialties
            """, curator_id=curator_id)
            record = result.single()
            return dict(record) if record else {}

    def get_customer_recent_purchase(self, customer_id: str) -> Optional[Dict]:
        """
        Finds a customer's most recent purchase that might be due for a review.
        Prioritizes purchases without a 'response' or 'review_date' property,
        or those purchased within the last 7 days.
        """
        with self.db.driver.session() as session:
            result = session.run("""
                MATCH (c:Customer {customer_id: $customer_id})-[p:PURCHASED]->(prod:Product)
                WHERE p.date IS NOT NULL
                AND (p.response IS NULL OR p.review_date IS NULL OR p.date >= date() - duration('P7D'))
                RETURN prod.product_id as product_id, prod.name as product_name,
                       p.date as purchase_date, p.satisfaction as current_satisfaction,
                       p.response as current_response
                ORDER BY p.date DESC
                LIMIT 1
            """, customer_id=customer_id)
            record = result.single()
            return dict(record) if record else None

    def update_purchase_review(self, customer_id: str, product_id: str, satisfaction: float, review_text: str) -> bool:
        """
        Updates the review details for a specific PURCHASED relationship.
        """
        with self.db.driver.session() as session:
            result = session.run("""
                MATCH (c:Customer {customer_id: $customer_id})-[p:PURCHASED]->(prod:Product {product_id: $product_id})
                SET p.satisfaction = $satisfaction,
                    p.response = $review_text,
                    p.review_date = date()
                RETURN p
            """, customer_id=customer_id, product_id=product_id,
                                 satisfaction=satisfaction, review_text=review_text)
            return result.single() is not None

    def find_products_by_criteria(self,
                                  style_preferences: List[str] = None,
                                  price_range: tuple = None,
                                  city: str = None,
                                  material_preferences: List[str] = None) -> List[Dict]:
        """Complex product discovery based on multiple criteria"""

        conditions = []
        params = {}

        if style_preferences:
            conditions.append(
                "EXISTS((product)-[:EMBODIES]->(:Style)) AND "
                "ANY(pref IN $style_prefs WHERE style.name CONTAINS pref OR any(c in style.characteristics where c CONTAINS pref))"
            )
            params['style_prefs'] = style_preferences

        if price_range:
            conditions.append(
                "product.price >= $min_price AND product.price <= $max_price")
            params['min_price'] = price_range[0]
            params['max_price'] = price_range[1]

        if city:
            conditions.append("city.city_id = $city")
            params['city'] = city

        if material_preferences:
            conditions.append(
                "EXISTS((artist)-[:USES]->(material:Material)) AND ANY(mat IN $material_prefs WHERE material.name CONTAINS mat)")
            params['material_prefs'] = material_preferences

        where_clause = "WHERE " + \
            " AND ".join(conditions) if conditions else ""

        with self.db.driver.session() as session:
            query = f"""
                MATCH (product:Product)<-[:CREATES]-(artist:Artist)
                MATCH (artist)-[:LIVES_IN]->(city:City)
                
                OPTIONAL MATCH (product)-[:EMBODIES]->(style:Style)
                OPTIONAL MATCH (artist)-[:USES]->(material:Material)

                {where_clause}
                
                RETURN product.product_id as product_id, product.name as product_name,
                       product.description as description, product.price as price,
                       product.dimensions as dimensions, product.in_stock as in_stock,
                       artist.artist_id as artist_id, artist.name as artist_name,
                       artist.bio as artist_bio, city.name as city,
                       COLLECT(DISTINCT style.name) as embodied_styles,
                       COLLECT(DISTINCT material.name) as artist_materials
                ORDER BY product.price ASC
            """

            result = session.run(query, **params)

            return [dict(record) for record in result]

# =============================================================================
# MCP SERVER INTEGRATION (Simplified Interface)
# =============================================================================


def setup_mcp_handlers(query_engine: ArtisanQueryEngine):
    """Setup MCP server handlers for the shopping agent"""

    handlers = {
        'find_similar_artists': query_engine.find_similar_artists,
        'discover_by_aesthetic': query_engine.discover_by_aesthetic,
        'get_artist_story': query_engine.get_artist_story,
        'find_products_by_criteria': query_engine.find_products_by_criteria
    }

    return handlers

# =============================================================================
# EXAMPLE USAGE & TESTING
# =============================================================================


def test_queries():
    """Test the query functions with mock data"""

    # Load environment variables from .env file
    load_dotenv()

    # Initialize database from environment variables for security
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    username = os.getenv("NEO4J_USERNAME", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "password")

    print(f"Connecting to Neo4j at {uri}...")
    db = ArtisanGraphDB(uri, username, password)

    try:
        # Setup schema and load data
        print("Setting up database...")
        db.create_constraints()
        db.load_mock_data()

        # Initialize query engine
        query_engine = ArtisanQueryEngine(db)

        # Test queries
        print("\n" + "="*50)
        print("Testing Similar Artists Query")
        similar = query_engine.find_similar_artists("maria_santos")
        for artist in similar:
            print(
                f"• {artist['name']} ({artist['city']}) - {artist['shared_styles']} shared styles")

        print("\n" + "="*50)
        print("Testing Aesthetic Discovery")
        organic_lovers = query_engine.discover_by_aesthetic(
            ["organic", "minimalism"])
        for result in organic_lovers:
            print(f"• {result['artist_name']} in {result['city']}")
            print(f"  Styles: {', '.join(result['matching_styles'])}")
            print(f"  Products: {len(result['products'])} items")

        print("\n" + "="*50)
        print("Testing Artist Story")
        story = query_engine.get_artist_story("maria_santos")
        print(f"• {story['name']} ({story['specialty']})")
        print(f"  Bio: {story['bio']}")
        print(f"  Location: {story['city']} ({story['scene_vibe']})")
        print(f"  Influences: {', '.join(story['influenced_by_styles'])}")
        print(f"  Materials: {', '.join(story['uses_materials'])}")

        print("\n✓ All queries working!")

    finally:
        db.close()


if __name__ == "__main__":
    test_queries()
