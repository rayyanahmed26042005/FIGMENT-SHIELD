"""
FIGMENT Network Agent — Neo4j Cypher query templates.
Used when connected to a real Neo4j instance.
"""

# Query to get merchant risk score and blacklist status
MERCHANT_RISK_QUERY = """
MATCH (m:Merchant {id: $merchant_vpa})
RETURN m.risk_score AS risk_score,
       m.blacklisted AS blacklisted,
       m.name AS name,
       m.category AS category
"""

# Query to count devices shared between users
SHARED_DEVICE_QUERY = """
MATCH (u1:User)-[:USED_DEVICE]->(d:Device {device_hash: $device_id})<-[:USED_DEVICE]-(u2:User)
WHERE u1.user_id <> u2.user_id
RETURN count(DISTINCT u2) AS shared_count
"""

# Query to find fraud cluster connections
FRAUD_NEIGHBORS_QUERY = """
MATCH (m:Merchant {id: $merchant_vpa})-[:CONNECTED_TO]->(fc:FraudCluster)
RETURN count(fc) AS fraud_cluster_count
"""

# Query to find blacklisted merchants paid by user
SHARED_RECEIVERS_QUERY = """
MATCH (u:User {user_id: $user_id})-[:PAID_TO]->(m:Merchant)
WHERE m.blacklisted = true
RETURN count(m) AS blacklisted_merchant_count
"""

# Query to check if merchant was reported
MERCHANT_REPORTS_QUERY = """
MATCH (m:Merchant {id: $merchant_vpa})<-[:REPORTED_BY]-(c:Complaint)
RETURN count(c) AS report_count
"""

# Seed query for creating initial graph data
SEED_MERCHANTS_QUERY = """
UNWIND $merchants AS m
MERGE (merchant:Merchant {id: m.id})
SET merchant.name = m.name,
    merchant.category = m.category,
    merchant.risk_score = m.risk,
    merchant.blacklisted = m.blacklisted
"""

SEED_USERS_QUERY = """
UNWIND $users AS u
MERGE (user:User {user_id: u.user_id})
SET user.risk_level = u.risk_level
"""

SEED_DEVICES_QUERY = """
UNWIND $devices AS d
MERGE (device:Device {device_hash: d.device_hash})
"""

SEED_RELATIONSHIPS_QUERY = """
UNWIND $relationships AS r
MATCH (from {id: r.from_id})
MATCH (to {id: r.to_id})
MERGE (from)-[rel:CONNECTED_TO]->(to)
"""
