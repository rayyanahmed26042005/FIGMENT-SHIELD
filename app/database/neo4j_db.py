"""
FIGMENT Database — Neo4j graph client with NetworkX in-memory fallback.
Manages merchant-device-account fraud relationships.
"""

from typing import Optional, Dict, Any, List

from app.utils.hashing import hash_device_id
from app.utils.logger import get_logger

logger = get_logger(__name__)

_HEX = set("0123456789abcdef")


def device_key(device_id: str) -> str:
    """Canonical graph key for a device.

    Device nodes are keyed by their SHA-256 hash, for two reasons. It keeps a
    raw device identifier out of yet another store (§12), and it gives the Neo4j
    path and the NetworkX fallback a single shared convention — previously the
    bootstrap wrote hashed ``Device`` nodes into Neo4j while the query matched on
    the raw id, so ``shared_device_count`` was silently always zero whenever
    Neo4j was actually connected.

    An already-hashed value is passed through unchanged so callers may supply
    either form.
    """
    text = str(device_id or "")
    lowered = text.lower()
    if len(lowered) == 64 and set(lowered) <= _HEX:
        return lowered
    return hash_device_id(text)


class InMemoryGraphDB:
    """
    In-memory graph database using NetworkX.
    Simulates Neo4j merchant/user/device/fraud-cluster relationships.
    """

    def __init__(self):
        import networkx as nx

        self._graph = nx.DiGraph()
        self._connected = True
        self._seed_default_data()
        logger.info("InMemoryGraphDB initialized with NetworkX (no real Neo4j)")

    @property
    def is_connected(self) -> bool:
        return self._connected

    def _seed_default_data(self):
        """Seed graph with sample merchants, users, devices, and fraud clusters."""
        g = self._graph

        # ── Fraud Clusters ──────────────────────────────────────
        for cluster_id in ["FC001", "FC002", "FC003"]:
            g.add_node(cluster_id, type="FraudCluster", cluster_id=cluster_id)

        # ── Blacklisted Merchants ───────────────────────────────
        blacklisted = [
            {"id": "scam_kyc@upi", "name": "Fake KYC Portal", "category": "UNKNOWN", "risk": 95},
            {"id": "lottery_win@upi", "name": "Lucky Winner Prize", "category": "UNKNOWN", "risk": 90},
            {"id": "cashback_offer@upi", "name": "Free Cashback Hub", "category": "UNKNOWN", "risk": 88},
            {"id": "refund_desk@upi", "name": "Refund Processing Desk", "category": "UNKNOWN", "risk": 85},
            {"id": "loan_instant@upi", "name": "Instant Loan Approval", "category": "UNKNOWN", "risk": 82},
        ]
        for m in blacklisted:
            g.add_node(m["id"], type="Merchant", blacklisted=True, **m)
            g.add_edge(m["id"], "FC001", relation="CONNECTED_TO")

        # ── Legitimate Merchants ────────────────────────────────
        legit = [
            {"id": "swiggy@okaxis", "name": "Swiggy", "category": "FOOD_DELIVERY", "risk": 2},
            {"id": "zomato@okhdfc", "name": "Zomato", "category": "FOOD_DELIVERY", "risk": 3},
            {"id": "amazon@okicici", "name": "Amazon", "category": "ELECTRONICS", "risk": 1},
            {"id": "flipkart@okaxis", "name": "Flipkart", "category": "ELECTRONICS", "risk": 2},
            {"id": "bigbasket@oksbi", "name": "BigBasket", "category": "GROCERY", "risk": 2},
            {"id": "electricity@oksbi", "name": "TSSPDCL", "category": "UTILITY", "risk": 1},
            {"id": "jio@okhdfc", "name": "Jio Recharge", "category": "RECHARGE", "risk": 1},
            {"id": "irctc@oksbi", "name": "IRCTC", "category": "TRAVEL", "risk": 2},
            {"id": "uber@okaxis", "name": "Uber India", "category": "TRAVEL", "risk": 3},
            {"id": "netflix@okicici", "name": "Netflix India", "category": "ENTERTAINMENT", "risk": 1},
        ]
        for m in legit:
            g.add_node(m["id"], type="Merchant", blacklisted=False, **m)

        # ── Sample Devices ──────────────────────────────────────
        for i in range(1, 11):
            g.add_node(device_key(f"DEV{i:03d}"), type="Device", device_hash=device_key(f"DEV{i:03d}"))

        # ── Sample Users ────────────────────────────────────────
        for i in range(1, 21):
            user_id = f"USR{i:04d}"
            g.add_node(user_id, type="User", user_id=user_id, risk_level="LOW")
            # Connect each user to 1-2 devices
            g.add_edge(user_id, device_key(f"DEV{(i % 10) + 1:03d}"), relation="USED_DEVICE")
            # Connect users to some merchants
            g.add_edge(user_id, legit[i % len(legit)]["id"], relation="PAID_TO")

        # ── Suspicious connections ──────────────────────────────
        # User USR0015 shares device with a scammer account
        g.add_edge("USR0015", device_key("DEV001"), relation="USED_DEVICE")
        g.add_node("SCAM_USR001", type="User", user_id="SCAM_USR001", risk_level="HIGH")
        g.add_edge("SCAM_USR001", device_key("DEV001"), relation="USED_DEVICE")
        g.add_edge("SCAM_USR001", "scam_kyc@upi", relation="PAID_TO")

        logger.info(
            f"Graph seeded: {g.number_of_nodes()} nodes, {g.number_of_edges()} edges"
        )

    async def get_merchant_risk(self, merchant_vpa: str) -> Dict[str, Any]:
        """Look up merchant risk score and blacklist status."""
        node = self._graph.nodes.get(merchant_vpa)
        if node and node.get("type") == "Merchant":
            return {
                "merchant_risk_score": node.get("risk", 0),
                "receiver_blacklisted": node.get("blacklisted", False),
                "merchant_name": node.get("name", "Unknown"),
                "merchant_category": node.get("category", "UNKNOWN"),
            }
        return {
            "merchant_risk_score": 0,
            "receiver_blacklisted": False,
            "merchant_name": "Unknown",
            "merchant_category": "UNKNOWN",
        }

    async def get_shared_device_count(self, device_id: str) -> int:
        """Count how many users share a device."""
        key = device_key(device_id)
        if key not in self._graph:
            return 0
        predecessors = [
            n for n in self._graph.predecessors(key)
            if self._graph.nodes[n].get("type") == "User"
        ]
        return len(predecessors)

    async def get_fraud_neighbors(self, merchant_vpa: str) -> int:
        """Count fraud cluster connections for a merchant."""
        if merchant_vpa not in self._graph:
            return 0
        successors = [
            n for n in self._graph.successors(merchant_vpa)
            if self._graph.nodes[n].get("type") == "FraudCluster"
        ]
        return len(successors)

    async def get_shared_receivers(self, user_id: str) -> int:
        """Count shared suspicious receivers for a user."""
        if user_id not in self._graph:
            return 0
        # Get merchants this user paid to
        paid_to = [
            n for n in self._graph.successors(user_id)
            if self._graph.edges[user_id, n].get("relation") == "PAID_TO"
        ]
        # Check how many are blacklisted
        blacklisted_count = sum(
            1 for m in paid_to
            if self._graph.nodes.get(m, {}).get("blacklisted", False)
        )
        return blacklisted_count

    async def get_full_network_features(
        self, merchant_vpa: str, device_id: str, user_id: str
    ) -> Dict[str, Any]:
        """Get all network features needed by the Network Agent."""
        merchant_info = await self.get_merchant_risk(merchant_vpa)
        shared_devices = await self.get_shared_device_count(device_id)
        fraud_neighbors = await self.get_fraud_neighbors(merchant_vpa)
        shared_receivers = await self.get_shared_receivers(user_id)

        merchant_node = self._graph.nodes.get(merchant_vpa, {})
        connected_entities = 0
        if merchant_vpa in self._graph:
            connected_entities = len(set(self._graph.predecessors(merchant_vpa))) + len(set(self._graph.successors(merchant_vpa)))
        return {
            "merchant_risk_score": merchant_info["merchant_risk_score"],
            "receiver_blacklisted": merchant_info["receiver_blacklisted"],
            "shared_device_count": shared_devices,
            "shared_receivers": shared_receivers,
            "fraud_neighbors": fraud_neighbors,
            "connected_entity_count": connected_entities,
            "mule_account": bool(merchant_node.get("mule_account", False)),
        }

    async def close(self):
        self._connected = False


class Neo4jClient:
    """
    Async Neo4j client.
    Falls back to InMemoryGraphDB when Neo4j is not available.
    """

    def __init__(self, uri: str, user: str, password: str):
        self._uri = uri
        self._user = user
        self._password = password
        self._driver = None
        self._connected = False
        self._fallback = InMemoryGraphDB()

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def fallback_graph(self):
        """The NetworkX graph behind the fallback path.

        Exposed so the bootstrap loader can seed the in-memory graph without
        reaching into private attributes. Both graphs are always seeded, so the
        Network Agent behaves the same whether or not Neo4j is running.
        """
        return self._fallback._graph

    async def execute_write(self, query: str, **params) -> bool:
        """Run a write Cypher statement against Neo4j.

        Returns ``False`` when Neo4j is not connected, which lets the caller
        treat "no graph database configured" as a normal, non-fatal state rather
        than an error — the NetworkX fallback still carries the same data.
        """
        if not (self._connected and self._driver):
            return False
        try:
            async with self._driver.session() as session:
                await session.run(query, **params)
            return True
        except Exception as exc:
            logger.warning("Neo4j write failed: %s", exc)
            return False

    async def connect(self) -> bool:
        """Attempt to connect to Neo4j."""
        try:
            from neo4j import AsyncGraphDatabase

            self._driver = AsyncGraphDatabase.driver(
                self._uri, auth=(self._user, self._password)
            )
            await self._driver.verify_connectivity()
            self._connected = True
            logger.info(f"Connected to Neo4j at {self._uri}")
            return True
        except Exception as e:
            logger.warning(f"Neo4j connection failed: {e}. Using in-memory graph.")
            self._connected = False
            return False

    async def get_merchant_risk(self, merchant_vpa: str) -> Dict[str, Any]:
        if self._connected and self._driver:
            try:
                async with self._driver.session() as session:
                    result = await session.run(
                        """
                        MATCH (m:Merchant {id: $vpa})
                        RETURN m.risk AS risk, m.blacklisted AS blacklisted,
                               m.name AS name, m.category AS category
                        """,
                        vpa=merchant_vpa,
                    )
                    record = await result.single()
                    if record:
                        return {
                            "merchant_risk_score": record["risk"] or 0,
                            "receiver_blacklisted": record["blacklisted"] or False,
                            "merchant_name": record["name"] or "Unknown",
                            "merchant_category": record["category"] or "UNKNOWN",
                        }
            except Exception:
                pass
        return await self._fallback.get_merchant_risk(merchant_vpa)

    async def get_full_network_features(
        self, merchant_vpa: str, device_id: str, user_id: str
    ) -> Dict[str, Any]:
        """Resolve all four graph signals in one round trip.

        The leading ``WITH`` is not cosmetic. This query used to open with a hard
        ``MATCH (m:Merchant {id: $merchant_vpa})``, which returns no rows at all
        when the payee has no Merchant node — an ordinary P2P transfer to a
        person, or a genuinely new merchant. ``result.single()`` then returned
        ``None`` and the whole call fell through to the NetworkX fallback, so the
        *real* graph's device-sharing count and blacklisted-receiver count were
        discarded precisely in the case where an unknown payee makes them most
        interesting. Nothing logged, because falling back is a legitimate path.

        A ``WITH`` of the parameters always yields exactly one row, so every
        ``OPTIONAL MATCH`` below can miss independently and the row still comes
        back with zeros. An absent merchant now reports risk 0 and blacklisted
        false — which is what the feature extractor's own defaults say — while
        the device and receiver subqueries keep answering from live data.
        """
        if self._connected and self._driver:
            try:
                async with self._driver.session() as session:
                    result = await session.run(
                        """
                        WITH $merchant_vpa AS vpa, $device_id AS dev, $user_id AS uid
                        OPTIONAL MATCH (m:Merchant {id: vpa})
                        OPTIONAL MATCH (m)-[:CONNECTED_TO]->(cluster:FraudCluster)
                        OPTIONAL MATCH (u:User)-[:USED_DEVICE]->(:Device {device_hash: dev})
                        OPTIONAL MATCH (:User {user_id: uid})-[:PAID_TO]->(blocked:Merchant {blacklisted: true})
                        RETURN coalesce(m.risk, 0) AS merchant_risk_score,
                               coalesce(m.blacklisted, false) AS receiver_blacklisted,
                               count(DISTINCT cluster) AS fraud_neighbors,
                               count(DISTINCT u) AS shared_device_count,
                               count(DISTINCT blocked) AS shared_receivers,
                               count(DISTINCT cluster) + count(DISTINCT u) + count(DISTINCT blocked) AS connected_entity_count,
                               coalesce(m.mule_account, false) AS mule_account
                        """,
                        merchant_vpa=merchant_vpa,
                        device_id=device_key(device_id),
                        user_id=user_id,
                    )
                    record = await result.single()
                    if record:
                        return dict(record)
            except Exception as exc:
                logger.warning("Neo4j network query failed; using NetworkX fallback: %s", exc)
        return await self._fallback.get_full_network_features(merchant_vpa, device_id, user_id)

    async def close(self):
        if self._driver:
            await self._driver.close()
        self._connected = False
