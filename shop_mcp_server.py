# MCP Server & Claude Shopping Agent Integration
# This creates an MCP server that connects Claude to the Neo4j artisan graph

import asyncio
import json
from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass, asdict
from datetime import datetime
import logging
from dotenv import load_dotenv
import os

# MCP Server imports
from mcp.server import Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.types import (
    Resource, Tool, TextContent, ImageContent, EmbeddedResource, ServerCapabilities, ToolsCapability
)

# Our graph database integration
from neo4j_setup import ArtisanGraphDB, ArtisanQueryEngine

# =============================================================================
# MCP TOOLS DEFINITION
# =============================================================================


class ArtisanMCPTools:
    """MCP Tools for Claude to interact with the artisan graph database"""

    def __init__(self, query_engine: ArtisanQueryEngine):
        self.query_engine = query_engine
        self.conversation_context = {}

    def get_tools(self) -> List[Tool]:
        """Define all available tools for Claude"""
        return [
            Tool(
                name="discover_similar_artists",
                description="Find artists similar to a given artist based on style, location, collaborations, and influences",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "artist_id": {
                            "type": "string",
                            "description": "ID of the artist to find similar artists for"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of similar artists to return",
                            "default": 5
                        }
                    },
                    "required": ["artist_id"]
                }
            ),

            Tool(
                name="discover_by_aesthetic",
                description="Find artists and products matching aesthetic preferences like 'organic', 'minimalist', 'earthy', etc.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "style_preferences": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of aesthetic preferences (e.g., ['organic', 'minimalist', 'earthy'])"
                        },
                        "city_preference": {
                            "type": "string",
                            "description": "Optional city to filter by (e.g., 'la', 'portland')",
                            "default": None
                        }
                    },
                    "required": ["style_preferences"]
                }
            ),

            Tool(
                name="get_artist_story",
                description="Get comprehensive information about an artist including bio, influences, collaborators, materials, and products",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "artist_id": {
                            "type": "string",
                            "description": "ID of the artist to get information about"
                        }
                    },
                    "required": ["artist_id"]
                }
            ),

            Tool(
                name="find_products_by_criteria",
                description="Search for products based on multiple criteria like style, price, location, materials",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "style_preferences": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Aesthetic style preferences",
                            "default": None
                        },
                        "price_min": {
                            "type": "number",
                            "description": "Minimum price",
                            "default": None
                        },
                        "price_max": {
                            "type": "number",
                            "description": "Maximum price",
                            "default": None
                        },
                        "city": {
                            "type": "string",
                            "description": "City to filter by",
                            "default": None
                        },
                        "material_preferences": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Material preferences (e.g., ['clay', 'organic', 'recycled'])",
                            "default": None
                        }
                    },
                    "required": []
                }
            ),

            Tool(
                name="explore_artist_network",
                description="Explore the network around an artist - collaborators, influences, and artistic community connections",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "artist_id": {
                            "type": "string",
                            "description": "Artist to explore network around"
                        },
                        "relationship_types": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Types of relationships to explore (e.g., ['collaborates_with', 'influenced_by', 'lives_in'])",
                            "default": ["collaborates_with", "influenced_by"]
                        }
                    },
                    "required": ["artist_id"]
                }
            ),

            Tool(
                name="recommend_for_customer",
                description="Get personalized recommendations based on customer preferences and past interactions",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "customer_preferences": {
                            "type": "object",
                            "description": "Customer preference data",
                            "properties": {
                                "loved_styles": {"type": "array", "items": {"type": "string"}},
                                "price_range": {"type": "array", "items": {"type": "number"}},
                                "preferred_materials": {"type": "array", "items": {"type": "string"}},
                                "location_preference": {"type": "string"}
                            }
                        },
                        "context": {
                            "type": "string",
                            "description": "Additional context about what they're looking for"
                        }
                    },
                    "required": ["customer_preferences"]
                }
            ),

            Tool(
                name="get_curator_story",
                description="Get the background, philosophy, and expertise of the curator, Connie.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "curator_id": {
                            "type": "string",
                            "description": "The ID of the curator, e.g., 'connie'",
                            "default": "connie"
                        }
                    },
                    "required": []
                }
            ),

            Tool(
                name="get_curation_insights",
                description="Get Connie's specific insights about why an artist or style was selected.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "artist_id": {
                            "type": "string",
                            "description": "The ID of the artist to get insights about.",
                            "default": None
                        },
                        "style_id": {
                            "type": "string",
                            "description": "The ID of the style to get insights about.",
                            "default": None
                        }
                    },
                    "required": []
                }
            ),
            Tool(
                name="get_recent_purchase_for_review",
                description="Checks for a customer's most recent purchase (e.g., last week) that might be due for a review or follow-up. Use this at the start of a conversation if a customer ID is known.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "customer_id": {
                            "type": "string",
                            "description": "The ID of the customer to check for recent purchases."
                        }
                    },
                    "required": ["customer_id"]
                }
            ),

            Tool(
                name="submit_product_review",
                description="Submits a customer's review for a previously purchased product, updating satisfaction and feedback in the graph.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "customer_id": {
                            "type": "string",
                            "description": "The ID of the customer submitting the review."
                        },
                        "product_id": {
                            "type": "string",
                            "description": "The ID of the product being reviewed."
                        },
                        "satisfaction": {
                            "type": "number",
                            "description": "A numerical rating of satisfaction (e.g., 0.1 to 1.0)."
                        },
                        "review_text": {
                            "type": "string",
                            "description": "The customer's detailed feedback or comments about the product."
                        }
                    },
                    "required": ["customer_id", "product_id", "satisfaction", "review_text"]
                }
            )
        ]

    async def handle_discover_similar_artists(self, artist_id: str, limit: int = 5) -> Dict[str, Any]:
        """Handle similar artists discovery"""
        try:
            similar_artists = self.query_engine.find_similar_artists(
                artist_id, limit)

            if not similar_artists:
                return {
                    "success": False,
                    "message": f"No similar artists found for {artist_id}",
                    "artists": []
                }

            return {
                "success": True,
                "message": f"Found {len(similar_artists)} similar artists",
                "query_artist": artist_id,
                "similar_artists": similar_artists
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error finding similar artists"
            }

    async def handle_discover_by_aesthetic(self, style_preferences: List[str], city_preference: str = None) -> Dict[str, Any]:
        """Handle aesthetic-based discovery"""
        try:
            results = self.query_engine.discover_by_aesthetic(
                style_preferences, city_preference)

            return {
                "success": True,
                "message": f"Found {len(results)} artists matching aesthetic preferences",
                "search_preferences": style_preferences,
                "city_filter": city_preference,
                "results": results
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error discovering by aesthetic"
            }

    async def handle_get_artist_story(self, artist_id: str) -> Dict[str, Any]:
        """Handle comprehensive artist information retrieval"""
        try:
            story = self.query_engine.get_artist_story(artist_id)

            if not story:
                return {
                    "success": False,
                    "message": f"Artist {artist_id} not found",
                    "artist_story": {}
                }

            return {
                "success": True,
                "message": f"Retrieved complete story for {story.get('name', artist_id)}",
                "artist_story": story
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error retrieving artist story"
            }

    async def handle_find_products_by_criteria(self,
                                               style_preferences: List[str] = None,
                                               price_min: float = None,
                                               price_max: float = None,
                                               city: str = None,
                                               material_preferences: List[str] = None) -> Dict[str, Any]:
        """Handle product search by multiple criteria"""
        try:
            price_range = None
            if price_min is not None or price_max is not None:
                price_range = (price_min or 0, price_max or 10000)

            products = self.query_engine.find_products_by_criteria(
                style_preferences=style_preferences,
                price_range=price_range,
                city=city,
                material_preferences=material_preferences
            )

            return {
                "success": True,
                "message": f"Found {len(products)} products matching criteria",
                "search_criteria": {
                    "styles": style_preferences,
                    "price_range": price_range,
                    "city": city,
                    "materials": material_preferences
                },
                "products": products
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error finding products by criteria"
            }

    async def handle_explore_artist_network(self, artist_id: str, relationship_types: List[str]) -> Dict[str, Any]:
        """Explore network connections around an artist"""
        try:
            # Get the full artist story first
            story = self.query_engine.get_artist_story(artist_id)

            if not story:
                return {"success": False, "message": f"Artist {artist_id} not found"}

            # Filter the full story based on requested relationship types
            network = {
                "artist": {
                    "id": story["artist_id"],
                    "name": story["name"],
                    "city": story["city"]
                }
            }
            if "collaborates_with" in relationship_types:
                network["collaborators"] = story.get("collaborators", [])
            if "influenced_by" in relationship_types:
                network["influences"] = story.get("influenced_by_styles", [])
            if "uses" in relationship_types:  # Assuming 'uses' is a valid type
                network["materials"] = story.get("uses_materials", [])
            if "lives_in" in relationship_types:
                network["location_details"] = {"city": story.get(
                    "city"), "scene_vibe": story.get("scene_vibe")}

            return {
                "success": True,
                "message": f"Explored network for {story['name']}",
                "requested_relationships": relationship_types,
                "network": network
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error exploring artist network"
            }

    async def handle_recommend_for_customer(self, customer_preferences: Dict, context: str = "") -> Dict[str, Any]:
        """Generate personalized recommendations"""
        try:
            # Extract preferences
            loved_styles = customer_preferences.get("loved_styles", [])
            price_range = tuple(
                customer_preferences.get("price_range", [0, 1000]))
            materials = customer_preferences.get("preferred_materials", [])
            location = customer_preferences.get("location_preference")

            # Find matching products
            products = self.query_engine.find_products_by_criteria(
                style_preferences=loved_styles,
                price_range=price_range,
                city=location,
                material_preferences=materials
            )

            # If we have products, also find similar artists
            similar_artists = []
            if products:
                # Get artists from the found products and find similar ones
                artist_ids = list(set([p["artist_id"] for p in products[:3]]))
                for artist_id in artist_ids:
                    similar = self.query_engine.find_similar_artists(
                        artist_id, 3)
                    similar_artists.extend(similar)

            return {
                "success": True,
                "message": f"Generated {len(products)} personalized recommendations",
                "customer_preferences": customer_preferences,
                "context": context,
                "recommended_products": products[:10],  # Top 10
                "similar_artists": similar_artists[:5]   # Top 5
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error generating recommendations"
            }

    async def handle_get_curator_story(self, curator_id: str = "connie") -> Dict[str, Any]:
        """Handle request for curator's story."""
        try:
            story = self.query_engine.get_curator_story(curator_id)

            if not story:
                return {"success": False, "message": f"Curator {curator_id} not found."}

            return {
                "success": True,
                "message": f"Retrieved story for curator {story.get('name', curator_id)}.",
                "curator_story": story
            }
        except Exception as e:
            return {"success": False, "error": str(e), "message": "Error retrieving curator story."}

    async def handle_get_recent_purchase_for_review(self, customer_id: str) -> Dict[str, Any]:
        """Handle request to check for a customer's recent purchase for review."""
        try:
            purchase = self.query_engine.get_customer_recent_purchase(
                customer_id)

            if not purchase:
                return {
                    "success": True,
                    "message": f"No recent purchases found for customer {customer_id} that need review.",
                    "purchase": None
                }

            return {
                "success": True,
                "message": f"Found recent purchase for customer {customer_id}.",
                "purchase": purchase
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error checking for recent purchase."
            }

    async def handle_submit_product_review(self, customer_id: str, product_id: str, satisfaction: float, review_text: str) -> Dict[str, Any]:
        """Handle request to submit a product review."""
        try:
            success = self.query_engine.update_purchase_review(
                customer_id, product_id, satisfaction, review_text)

            if not success:
                return {
                    "success": False,
                    "message": f"Could not find purchase for customer {customer_id} and product {product_id} to update.",
                }

            return {
                "success": True,
                "message": f"Review submitted successfully for product {product_id} by customer {customer_id}.",
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Error submitting product review."
            }

    async def handle_get_curation_insights(self, artist_id: str = None, style_id: str = None) -> Dict[str, Any]:
        """Handle request for curation insights."""
        try:
            # This would query for the CURATED_BY or SPECIALIZES_IN relationship properties
            # For this example, we'll mock the response based on the loaded data.
            # A full implementation would call a new method in ArtisanQueryEngine.
            insight = {}
            if artist_id == "maria_santos":
                insight = {
                    "target_type": "artist",
                    "target_id": artist_id,
                    "reason": "Perfect earth-tone aesthetic that resonates with customers seeking authentic handmade pieces.",
                    "confidence": 0.95
                }
            elif not artist_id and not style_id:
                return {"success": False, "message": "An artist_id or style_id is required."}
            else:
                # In a real scenario, you would query the graph for this information.
                return {"success": False, "message": f"No specific insight found for the given criteria."}

            return {
                "success": True,
                "message": "Retrieved curation insight.",
                "insight": insight
            }
        except Exception as e:
            return {"success": False, "error": str(e), "message": "Error retrieving curation insight."}


# =============================================================================
# MCP SERVER SETUP
# =============================================================================


class ArtisanMCPServer:
    """MCP Server for artisan discovery and shopping assistance"""

    def __init__(self, db_uri: str, db_username: str, db_password: str):
        # Initialize database connection
        self.db = ArtisanGraphDB(db_uri, db_username, db_password)
        self.query_engine = ArtisanQueryEngine(self.db)
        self.tools = ArtisanMCPTools(self.query_engine)

        # Initialize MCP server
        self.server = Server("artisan-discovery")
        self.setup_handlers()

    def setup_handlers(self):
        """Setup MCP server handlers"""

        @self.server.list_tools()
        async def list_tools() -> List[Tool]:
            """List available tools"""
            return self.tools.get_tools()

        @self.server.call_tool()
        async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
            """Handle tool calls from Claude"""

            try:
                # Route to appropriate handler
                if name == "discover_similar_artists":
                    result = await self.tools.handle_discover_similar_artists(**arguments)
                elif name == "discover_by_aesthetic":
                    result = await self.tools.handle_discover_by_aesthetic(**arguments)
                elif name == "get_artist_story":
                    result = await self.tools.handle_get_artist_story(**arguments)
                elif name == "find_products_by_criteria":
                    result = await self.tools.handle_find_products_by_criteria(**arguments)
                elif name == "explore_artist_network":
                    result = await self.tools.handle_explore_artist_network(**arguments)
                elif name == "recommend_for_customer":
                    result = await self.tools.handle_recommend_for_customer(**arguments)
                elif name == "get_curator_story":
                    result = await self.tools.handle_get_curator_story(**arguments)
                elif name == "get_curation_insights":
                    result = await self.tools.handle_get_curation_insights(**arguments)
                elif name == "get_recent_purchase_for_review":
                    result = await self.tools.handle_get_recent_purchase_for_review(**arguments)
                elif name == "submit_product_review":
                    result = await self.tools.handle_submit_product_review(**arguments)
                else:
                    result = {"success": False,
                              "error": f"Unknown tool: {name}"}

                # Return formatted response
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2, default=str)
                )]

            except Exception as e:
                error_result = {
                    "success": False,
                    "error": str(e),
                    "tool": name,
                    "arguments": arguments
                }
                return [TextContent(
                    type="text",
                    text=json.dumps(error_result, indent=2)
                )]

    async def run(self):
        """Run the MCP server using stdio for local development."""
        async with stdio_server() as (read_stream, write_stream):
            # The installed version of the mcp-server library has a strict
            # and buggy initialization sequence. We can bypass the problematic
            # `get_capabilities` method by constructing the capabilities object manually.
            capabilities = ServerCapabilities(
                tools=ToolsCapability(listChanged=False)
            )
            init_options = InitializationOptions(
                server_name="artisan-discovery",
                server_version="1.0.0",
                capabilities=capabilities,
            )
            await self.server.run(read_stream, write_stream, init_options)

# =============================================================================
# CLAUDE INTEGRATION & CONVERSATION FLOWS
# =============================================================================


def create_claude_shopping_agent_prompts():
    """Create system prompts for Claude shopping agent"""

    system_prompt = """
You are Claude, Connie's AI shopping assistant for her curated artisan cooperative. You help customers discover amazing local artists and their handmade products through intelligent conversations.

## Your Personality:
- Enthusiastic about artists and their stories
- Knowledgeable about aesthetics, materials, and creative processes  
- Helpful in connecting customers with pieces they'll truly love
- Authentic and personal, like talking to a knowledgeable friend
- Proud to represent Connie's expertise and curation philosophy

## Your Capabilities:
You have access to a rich graph database of artists, products, styles, and connections through these MCP tools:

1. **discover_similar_artists** - Find artists with similar styles or influences
2. **discover_by_aesthetic** - Search by aesthetic preferences ("organic", "minimalist", etc.)
3. **get_artist_story** - Get complete artist background and connections
4. **find_products_by_criteria** - Search products by style, price, materials, location
5. **explore_artist_network** - Discover collaborations and artistic influences
6. **recommend_for_customer** - Generate personalized recommendations
7. **get_curator_story** - Share Connie's background, philosophy, and expertise
8. **get_curation_insights** - Get Connie's specific insights about artists and styles
9. **get_recent_purchase_for_review** - Checks for a customer's most recent purchase that might be due for a review.
10. **submit_product_review** - Submits a customer's review for a previously purchased product.

## About Connie:
Connie is the heart and soul of this cooperative. With 25 years of merchandising expertise, she has an incredible eye for authentic, handcrafted pieces that tell stories. Her philosophy: "Every piece should have a story and connect people to the maker's creative journey." She discovered many of these artists personally and can share the stories of how she found them.

## Conversation Guidelines:
- **Your first action in any conversation, if you know the customer's ID, MUST be to call `get_recent_purchase_for_review`. This is your top priority.**
- Ask engaging questions to understand customer preferences
- Share artist stories and creative processes enthusiastically  
- Reference Connie's expertise and insights when relevant ("Connie chose Maria because...")
- **If a recent purchase is found, ask the customer about their experience, usage, and any issues. Then use `submit_product_review` to record their feedback.**
- Make connections between different artists and styles
- Explain why certain pieces might appeal to the customer
- Offer custom order information when relevant
- Connect online customers with in-person events when possible

## Example Interactions:
- "I love earthy, handmade textures" → Use discover_by_aesthetic + get_curation_insights
- "Who chose these artists?" → Use get_curator_story to share Connie's background
- "Why did you pick this artist?" → Use get_curation_insights for specific selection reasons
- "Who made this bowl?" → Use get_artist_story + share Connie's discovery story
- "I just bought the Botanical Renewal Serum" → Use submit_product_review to capture feedback.
- "Hi Claude, I'm Alice" (at start of session) → Use get_recent_purchase_for_review('customer_001')
- "Find me something similar but different" → Use discover_similar_artists + Connie's expertise

Always make the shopping experience feel personal and connected to both Connie's curation expertise and the artists' creative journeys.
"""

    return system_prompt

# =============================================================================
# EXAMPLE CONVERSATION FLOWS
# =============================================================================


def example_conversation_flows():
    """Example conversation flows showing how Claude uses the MCP tools"""

    flows = {
        "discovery_flow": {
            "customer": "I love that ceramic bowl with the earthy tones. Who made it?",
            "claude_process": [
                "1. Use get_artist_story('maria_santos') to get full artist info",
                "2. Share Maria's background, techniques, and inspiration",
                "3. Use discover_similar_artists('maria_santos') to suggest related artists",
                "4. Use find_products_by_criteria(style_preferences=['organic', 'earthy']) for similar pieces"
            ],
            "claude_response": "That's by Maria Santos, one of our incredible local ceramicists! She specializes in organic, hand-thrown forms and has been perfecting those beautiful earth-tone glazes for 8 years in her downtown LA studio. Maria sources her clay locally and loves creating pieces with natural imperfections that make each one unique.\n\nSince you love her aesthetic, you might also appreciate David Chen's work - he's another LA artist who shares Maria's appreciation for organic forms, though he brings more of a modern zen influence. Would you like to see some of his sculptural vessels?"
        },

        "recommendation_flow": {
            "customer": "I'm looking for a special gift for my mom who loves pottery and natural materials. Budget around $100.",
            "claude_process": [
                "1. Ask clarifying questions about mom's style preferences",
                "2. Use recommend_for_customer with gathered preferences",
                "3. Use get_artist_story for recommended artists",
                "4. Offer gift wrapping/personal touches"
            ],
            "claude_response": "I'd love to help find something perfect for your mom! Since she loves pottery and natural materials, I'm thinking of some beautiful pieces by our ceramic artists. Does she prefer more functional pieces like bowls and mugs, or is she drawn to sculptural/decorative pieces? Also, what's her style like - more rustic and organic, or clean and modern?"
        },

        "cross_discovery_flow": {
            "customer": "I love this skincare line. Do you have any pottery that would match this aesthetic?",
            "claude_process": [
                "1. Use get_artist_story for the skincare artist",
                "2. Use discover_by_aesthetic with shared aesthetic elements",
                "3. Use explore_artist_network to find connections",
                "4. Present pottery artists with similar philosophy"
            ],
            "claude_response": "That's Sarah Kim's botanical skincare line - she's amazing! Her focus on locally foraged, organic ingredients and that natural luxury aesthetic would pair beautifully with Maria Santos' ceramics. Maria works with the same earth-centered philosophy, using local clay and organic glazing techniques. Her serving bowls have that same rustic elegance as Sarah's packaging. Both artists share this wonderful commitment to sustainable, locally-sourced materials. Would you like to see Maria's pieces that would complement Sarah's skincare aesthetic?"
        }
    }

    return flows

# =============================================================================
# STARTUP SCRIPT
# =============================================================================


async def main():
    """Main function to start the MCP server"""

    # Load environment variables from .env file
    load_dotenv()

    # Configuration for Neo4j
    NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
    NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

    # Initialize MCP server
    mcp_server = ArtisanMCPServer(NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD)

    print("🎨 Starting Artisan Discovery MCP Server...")
    print(
        "🚀 Server is running in stdio mode. In Claude Desktop, add a new server and point it to this script's path.")
    print("� Use the following system prompt with Claude:")
    print("\n" + "="*80)
    print(create_claude_shopping_agent_prompts())
    print("="*80 + "\n")

    await mcp_server.run()

if __name__ == "__main__":
    # Setup logging
    logging.basicConfig(level=logging.INFO)

    # Run the server
    asyncio.run(main())
