import pytest
from src.database import get_db_connection
from src.extraction import StructuredExtractor
from src.graph import TemporalKnowledgeGraph

def test_temporal_knowledge_graph():
    # Ensure extractions are stored first
    StructuredExtractor().extract_and_store_all()

    kg = TemporalKnowledgeGraph()
    kg.build_from_db()

    assert kg.graph.number_of_nodes() >= 20
    assert kg.graph.number_of_edges() >= 15

    # Test supersession edge
    supersedes_edges = [
        (u, v, d) for u, v, d in kg.graph.edges(data=True) if d.get("relation") == "SUPERSEDES"
    ]
    assert len(supersedes_edges) >= 2

    # Test temporal query
    # Check decision for THR-008
    results_oct18 = kg.query_as_of("THR-008", as_of_date="2026-10-18")
    assert len(results_oct18) > 0

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM kg_nodes")
    node_count = cur.fetchone()[0]
    assert node_count >= 20
    conn.close()
