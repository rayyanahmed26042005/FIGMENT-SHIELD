// ============================================================
// FIGMENT Neo4j Graph Database Seed Script (Production Version)
// Indexes, Constraints, Node Initializations & Fraud Relationships
// ============================================================

// 1. Constraints & Indexes
CREATE CONSTRAINT user_id_unique IF NOT EXISTS FOR (u:User) REQUIRE u.user_id IS UNIQUE;
CREATE CONSTRAINT merchant_id_unique IF NOT EXISTS FOR (m:Merchant) REQUIRE m.id IS UNIQUE;
CREATE CONSTRAINT device_hash_unique IF NOT EXISTS FOR (d:Device) REQUIRE d.device_hash IS UNIQUE;
CREATE CONSTRAINT cluster_id_unique IF NOT EXISTS FOR (fc:FraudCluster) REQUIRE fc.cluster_id IS UNIQUE;

CREATE INDEX merchant_blacklisted_idx IF NOT EXISTS FOR (m:Merchant) ON (m.blacklisted);
CREATE INDEX merchant_risk_idx IF NOT EXISTS FOR (m:Merchant) ON (m.risk_score);

// 2. Fraud Clusters
MERGE (fc1:FraudCluster {cluster_id: 'FC001'}) SET fc1.name = 'KYC Phishing Syndicate';
MERGE (fc2:FraudCluster {cluster_id: 'FC002'}) SET fc2.name = 'Fake Cashback Ring';
MERGE (fc3:FraudCluster {cluster_id: 'FC003'}) SET fc3.name = 'Instant Loan Scam Cluster';

// 3. Blacklisted Merchants
MERGE (m1:Merchant {id: 'BLK001'}) SET m1.name = 'FraudMerchant1', m1.category = 'SCAM', m1.risk_score = 95, m1.blacklisted = true;
MERGE (m2:Merchant {id: 'BLK002'}) SET m2.name = 'FraudMerchant2', m2.category = 'SCAM', m2.risk_score = 98, m2.blacklisted = true;
MERGE (m3:Merchant {id: 'BLK003'}) SET m3.name = 'FraudMerchant3', m3.category = 'SCAM', m3.risk_score = 95, m3.blacklisted = true;
MERGE (m4:Merchant {id: 'BLK004'}) SET m4.name = 'FraudMerchant4', m4.category = 'SCAM', m4.risk_score = 98, m4.blacklisted = true;
MERGE (m5:Merchant {id: 'BLK005'}) SET m5.name = 'FraudMerchant5', m5.category = 'SCAM', m5.risk_score = 99, m5.blacklisted = true;
MERGE (m6:Merchant {id: 'scam_kyc@upi'}) SET m6.name = 'Fake KYC Portal', m6.category = 'SCAM', m6.risk_score = 95, m6.blacklisted = true;
MERGE (m7:Merchant {id: 'lottery_win@upi'}) SET m7.name = 'Lucky Winner Prize', m7.category = 'SCAM', m7.risk_score = 90, m7.blacklisted = true;

// 4. Legitimate Merchants
MERGE (m10:Merchant {id: 'MER001'}) SET m10.name = 'Swiggy', m10.category = 'SHOPPING', m10.risk_score = 8, m10.blacklisted = false;
MERGE (m11:Merchant {id: 'MER002'}) SET m11.name = 'Amazon', m11.category = 'FOOD', m11.risk_score = 12, m11.blacklisted = false;
MERGE (m12:Merchant {id: 'MER003'}) SET m12.name = 'Flipkart', m12.category = 'UTILITY', m12.risk_score = 2, m12.blacklisted = false;
MERGE (m13:Merchant {id: 'MER004'}) SET m13.name = 'Zomato', m13.category = 'FOOD', m13.risk_score = 8, m13.blacklisted = false;
MERGE (m14:Merchant {id: 'swiggy@okaxis'}) SET m14.name = 'Swiggy', m14.category = 'FOOD_DELIVERY', m14.risk_score = 2, m14.blacklisted = false;
MERGE (m15:Merchant {id: 'zomato@okhdfc'}) SET m15.name = 'Zomato', m15.category = 'FOOD_DELIVERY', m15.risk_score = 3, m15.blacklisted = false;

// 5. Connect Merchants to Fraud Clusters
MERGE (m1)-[:CONNECTED_TO]->(fc1);
MERGE (m2)-[:CONNECTED_TO]->(fc1);
MERGE (m3)-[:CONNECTED_TO]->(fc2);
MERGE (m4)-[:CONNECTED_TO]->(fc2);
MERGE (m5)-[:CONNECTED_TO]->(fc3);
MERGE (m6)-[:CONNECTED_TO]->(fc1);
MERGE (m7)-[:CONNECTED_TO]->(fc2);

// 6. Devices & Users Sample Relations
MERGE (d1:Device {device_hash: 'DEV001'});
MERGE (d2:Device {device_hash: 'DEV002'});
MERGE (d3:Device {device_hash: 'DEV_SUSP_01'});

MERGE (u1:User {user_id: 'USR0001'}) SET u1.risk_level = 'LOW';
MERGE (u2:User {user_id: 'USR0003'}) SET u2.risk_level = 'LOW';
MERGE (u3:User {user_id: 'USR0044'}) SET u3.risk_level = 'HIGH';

MERGE (u1)-[:USED_DEVICE]->(d1);
MERGE (u2)-[:USED_DEVICE]->(d2);
MERGE (u3)-[:USED_DEVICE]->(d3);

MERGE (u1)-[:PAID_TO {risk_weight: 8}]->(m10);
MERGE (u2)-[:PAID_TO {risk_weight: 98}]->(m4);
MERGE (u3)-[:PAID_TO {risk_weight: 99}]->(m5);
