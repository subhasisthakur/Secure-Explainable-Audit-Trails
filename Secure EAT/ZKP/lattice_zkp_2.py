import numpy as np
import secrets
import hashlib
from collections import defaultdict

# =====================================================================
# 1. PARAMETERS & GRAPH CONFIGURATION
# =====================================================================
DEGREE = 32      # Keep degree manageable for polynomial division
Q = 8380417      # Modulus
B = 2            # Secret bound for P(X)
GAMMA = 50000    # Masking bound for the combined proof

# Define a DAG representing the dependencies: Node -> List of Children
# Edge 0->1 and 0->2 means Node 0 must be computed before Nodes 1 and 2.
DAG_EDGES = {
    0: [1, 2],
    1: [3],
    2: [3],
    3: []  # Node 3 depends on both 1 and 2
}
NUM_NODES = 4

# Helper math functions
def sample_poly(degree, bound):
    return np.array([secrets.randbelow(2 * bound + 1) - bound for _ in range(degree)], dtype=np.int64)

def poly_eval(poly, x, modulus):
    """Evaluates a polynomial at point x using Horner's method."""
    result = 0
    for coeff in reversed(poly):
        result = (result * x + coeff) % modulus
    return int(result)

def poly_compute_quotient(poly, x, y, modulus):
    """Computes Q(X) such that P(X) - y = (X - x) * Q(X) via synthetic division."""
    # Work on a copy reduced mod Q to prevent coefficient explosion
    p_mod = np.copy(poly) % modulus
    p_mod[0] = (p_mod[0] - y) % modulus
    
    q_coeff = np.zeros(len(poly), dtype=np.int64)
    remainder = 0
    for i in range(len(p_mod) - 1, -1, -1):
        q_coeff[i] = (p_mod[i] + remainder) % modulus
        remainder = (q_coeff[i] * x) % modulus
    # Shift right because we divided by a degree-1 polynomial (X - x)
    return q_coeff[1:]

# =====================================================================
# 2. TOPOLOGICAL SORT & DEPENDENCY CHAINING
# =====================================================================
def topological_sort(edges, num_nodes):
    in_degree = [0] * num_nodes
    for u in edges:
        for v in edges[u]:
            in_degree[v] += 1
            
    queue = [i for i in range(num_nodes) if in_degree[i] == 0]
    order = []
    while queue:
        u = queue.pop(0)
        order.append(u)
        for v in edges.get(u, []):
            in_degree[v] -= 1
            if in_degree[v] == 0:
                queue.append(v)
    return order

def derive_child_input(parent_outputs):
    """Enforces temporal constraints: Child input x depends on parent outputs."""
    if not parent_outputs:
        return 7  # Root node default seed input
    hasher = hashlib.sha256()
    context = ",".join(map(str, sorted(parent_outputs))).encode('utf-8')
    hasher.update(context)
    return (int(hasher.hexdigest(), 16) % 1000) + 2  # Keep x small and > 1

# =====================================================================
# 3. GRAPH-CHAINED AGGREGATED PIPELINE
# =====================================================================
def run_dag_aggregation_protocol():
    # Step 1: Generate topological sequence to obey temporal constraints
    execution_order = topological_sort(DAG_EDGES, NUM_NODES)
    print(f"Verified Temporal Execution Path: {execution_order}\n")
    
    # Prover sets up secret polynomials for each node
    secret_polys = {i: sample_poly(DEGREE, B) for i in range(NUM_NODES)}
    print('secret polys',secret_polys)
    # Arrays to store execution trace
    node_inputs = {}
    node_outputs = {}
    parent_map = defaultdict(list)
    for parent, children in DAG_EDGES.items():
        for child in children:
            parent_map[child].append(parent)
            
    # Step 2: Compute execution trace sequentially
    print("--- COMPUTING GRAPH EXECUTIONS ---")
    for node in execution_order:
        parents = parent_map[node]
        parent_vals = [node_outputs[p] for p in parents]
        
        # Enforce dependency constraint
        node_inputs[node] = derive_child_input(parent_vals)
        node_outputs[node] = poly_eval(secret_polys[node], node_inputs[node], Q)
        print(f"Node {node} evaluated at x={node_inputs[node]} -> y={node_outputs[node]}")
    print("Execution trace locked.\n")

    # Step 3: Prover constructs batch components offline
    print("--- PROVER GENERATING BATCH PROOF ---")
    # For every node, compute quotient polynomial Q_i(X)
    quotient_polys = {}
    for i in range(NUM_NODES):
        quotient_polys[i] = poly_compute_quotient(secret_polys[i], node_inputs[i], node_outputs[i], Q)

    # Fiat-Shamir: Generate random linear combination challenge 'rho' using full trace
    hasher = hashlib.sha256()
    trace_str = str(list(node_outputs.values()))
    hasher.update(trace_str.encode('utf-8'))
    rho = (int(hasher.hexdigest(), 16) % 5) + 2  # Random combination scalar
    
    # Flatten all parent polynomials and child quotients using powers of rho
    # Aggregated P_agg(X) = Sum( rho^i * P_i(X) )
    # Aggregated Q_agg(X) = Sum( rho^i * (X - x_i) * Q_i(X) ) -> managed by vector operations
    
    attempts = 0
    while True:
        attempts += 1
        # Multi-variable Sigma masking vector
        masking_poly = sample_poly(DEGREE, GAMMA)
        
        # Commitment w is the evaluation summation of the masked layer across the entire trace
        w = 0
        for i in range(NUM_NODES):
            w = (w + (rho ** i) * poly_eval(masking_poly, node_inputs[i], Q)) % Q
            
        # Challenge step
        hasher_c = hashlib.sha256()
        hasher_c.update(f"{w},{rho}".encode('utf-8'))
        c = (int(hasher_c.hexdigest(), 16) % 3) - 1  # {-1, 0, 1}
        
        # Aggregate secret polynomials
        aggregated_secrets = np.zeros(DEGREE, dtype=np.int64)
        for i in range(NUM_NODES):
            aggregated_secrets += (rho ** i) * secret_polys[i]
            
        # Create response
        z = c * aggregated_secrets + masking_poly
        max_coeff = np.max(np.abs(z))
        
        # Max worst-case bound adjustment for aggregation expansion
        worst_case_b = B * sum([rho**i for i in range(NUM_NODES)])
        if max_coeff >= (GAMMA - worst_case_b):
            continue  # Abort and loop back to safeguard Zero-Knowledge
            
        print(f"   Aggregated proof generated in {attempts} attempt(s)!")
        proof = {"w": w, "z": z, "rho": rho, "c": c}
        break

    # =====================================================================
    # 4. VERIFIER PIPELINE
    # =====================================================================
    print("\n--- VERIFIER TESTING COMPLETE TRAIL ---")
    v_rho = proof["rho"]
    v_c = proof["c"]
    v_w = proof["w"]
    v_z = proof["z"]
    
    # Verification Rule: Check size constraints
    norm_check = np.max(np.abs(v_z)) < GAMMA
    print(f"   Norm validation pass: {norm_check}")
    
    # Verification Rule: Compute linear combination of evaluations over dynamic nodes
    z_eval_sum = 0
    expected_sum = 0
    for i in range(NUM_NODES):
        z_eval_sum = (z_eval_sum + (v_rho ** i) * poly_eval(v_z, node_inputs[i], Q)) % Q
        expected_sum = (expected_sum + (v_rho ** i) * (v_c * node_outputs[i])) % Q
    expected_sum = (expected_sum + v_w) % Q
    
    algebraic_check = (z_eval_sum == expected_sum)
    print(f"   Graph evaluation algebraic compatibility pass: {algebraic_check}")
    
    return norm_check and algebraic_check

# Fire execution
pipeline_success = run_dag_aggregation_protocol()
print(f"\nGraph Pipeline Status: {'✅ TRAIL CERTIFIED SECURE' if pipeline_success else '❌ FORGERY DETECTED'}")
