import numpy as np
import secrets
import hashlib
import math
np.math = math

# =====================================================================
# 1. PARAMETERS & MATHEMATICAL HELPERS
# =====================================================================
Q = 8380417      # Prime field modulus for lattice operations
B = 5            # Secret bound for simulated embedding values
GAMMA = 1000000  # Large masking blinder bound for Zero-Knowledge security

def poly_eval(poly_coeffs, x, modulus):
    """Evaluates a polynomial (highest degree coefficient first) at point x."""
    result = 0
    for coeff in poly_coeffs:
        result = (result * x + coeff) % modulus
    return int(result)

def compute_taylor_coefficients(degree: int = 4) -> list:
    """Returns Taylor expansion coefficients for e^z from highest degree to constant."""
    coeffs = []
    for d in range(degree, 0, -1):
        factorial = float(np.math.factorial(d))
        coeffs.append(1.0 / factorial)
    coeffs.append(1.0)  # Linear term
    coeffs.append(1.0)  # Constant term
    return coeffs

# =====================================================================
# 2. INTEGRATED PIPELINE WITH COMPOSITE ZKP ENGINE
# =====================================================================
class ZKPolynomialVerifier:
    def __init__(self, embedding_dim: int = 1024):
        # Mock weights and biases matching DeBERTa architecture dimensions
        # Quantized into integer fields modulo Q
        np.random.seed(42)
        self.W = np.random.randint(-2, 3, size=(3, embedding_dim), dtype=np.int64)
        self.b = np.random.randint(-10, 11, size=(3,), dtype=np.int64)
        self.labels = ["contradiction", "entailment", "neutral"]
        self.embedding_dim = embedding_dim

    def evaluate_and_prove(self, h_cls: np.ndarray, degree: int = 4) -> dict:
        print("\n================================================================")
        print("🧬 EXECUTING LINEAR PROJECTION & TAYLOR POLYNOMIAL PIPELINE")
        print("================================================================")
        
        # --- STEP 1: PUBLIC POLYNOMIAL INITIALIZATION ---
        float_coeffs = compute_taylor_coefficients(degree)
        # Scale float coefficients into integer field elements modulo Q
        scale_factor = np.math.factorial(degree)
        taylor_poly_int = [int(round(c * scale_factor)) % Q for c in float_coeffs]
        
        # --- STEP 2: PIPELINE COMPUTATION ---
        # Linear projection: z = W * h + b
        logits = (np.dot(self.W, h_cls) + self.b) % Q
        
        # Map inputs through the scaled integer Taylor Polynomial
        poly_terms = []
        for idx, z_val in enumerate(logits):
            evaluated_term = poly_eval(taylor_poly_int, z_val, Q)
            poly_terms.append(evaluated_term)
            print(f"  * Label: {self.labels[idx]:13} | Logit z: {z_val:6} -> Public Poly Output: {evaluated_term}")
        
        poly_terms = np.array(poly_terms, dtype=np.int64)
        
        # Public fraction probabilities calculation
        probabilities = poly_terms / np.sum(poly_terms)
        scores = {self.labels[i]: float(probabilities[i]) for i in range(3)}
        scores["prediction"] = self.labels[np.argmax(logits)]
        print(f"\n  [PUBLIC OUTPUT] Mapped Softmax Probabilities: {scores}")

        # --- STEP 3: PROVER GENERATES ZERO-KNOWLEDGE PROOF ---
        print("\n--- PROVER GENERATING ZKP OVER CONSTRAINTS ---")
        
        # 1. Commit the hidden input vector h_cls
        hasher_comm = hashlib.sha256()
        hasher_comm.update(h_cls.tobytes())
        h_commitment = hasher_comm.hexdigest()
        print(f"  [COMMITMENT] Hidden Vector h_cls hash locked: {h_commitment}")

        # 2. Fiat-Shamir: Generate random linear evaluation point alpha and batching factor rho
        hasher_fs = hashlib.sha256()
        hasher_fs.update(f"{h_commitment},{list(poly_terms)}".encode('utf-8'))
        alpha = (int(hasher_fs.hexdigest(), 16) % (Q - 2)) + 1
        rho = (int(hasher_fs.hexdigest(), 16) % 5) + 2

        # 3. Blinding / Masking Loop to shield hidden input coefficients
        attempts = 0
        while True:
            attempts += 1
            mask_h = np.array([secrets.randbelow(2 * GAMMA + 1) - GAMMA for _ in range(self.embedding_dim)], dtype=np.int64)
            
            # Compute evaluation trace offsets at challenge points
            mask_z = np.dot(self.W, mask_h) % Q
            
            w_vals = []
            for i in range(3):
                # Evaluate public polynomial properties over the masked trajectory
                w_val = poly_eval(taylor_poly_int, mask_z[i], Q)
                w_vals.append(w_val)
                
            w_agg = sum((rho ** i) * w_vals[i] for i in range(3)) % Q

            # Generate binary/ternary challenge scalar c
            hasher_c = hashlib.sha256()
            hasher_c.update(f"{w_agg},{alpha},{rho}".encode('utf-8'))
            c = (int(hasher_c.hexdigest(), 16) % 3) - 1

            # Compute responses
            z_response_h = c * h_cls + mask_h

            # Lattice Rejection Sampling: Prevent hidden input data from leaking out through signature bounds
            if np.max(np.abs(z_response_h)) >= (GAMMA - B):
                continue
                
            print(f"  ZK Proof components computed successfully in {attempts} attempt(s)!")
            proof = {
                "z_h": z_response_h,
                "w_agg": w_agg,
                "alpha": alpha,
                "rho": rho,
                "c": c,
                "h_commitment": h_commitment,
                "poly_terms": poly_terms,
                "taylor_poly_int": taylor_poly_int
            }
            break

        return scores, proof

    # =====================================================================
    # 3. VERIFIER ENGINE
    # =====================================================================
    def verify_proof(self, proof: dict) -> bool:
        print("\n--- VERIFIER EVALUATING ZK PROOF OVER UNCONCEALED OUTPUTS ---")
        v_zh = proof["z_h"]
        v_w = proof["w_agg"]
        v_alpha = proof["alpha"]
        v_rho = proof["rho"]
        v_c = proof["c"]
        v_outputs = proof["poly_terms"]
        v_poly = proof["taylor_poly_int"]

        # Rule 1: Structural Size Norm Check
        norm_pass = np.max(np.abs(v_zh)) < GAMMA
        print(f"   * Step 1: Norm Size Boundary Validation: {norm_pass}")

        # Rule 2: Verify consistency against public inputs, weights, and biases
        # Reconstruct the responses mapped through linear projection layers
        reconstructed_z = (np.dot(self.W, v_zh) + v_c * self.b) % Q

        lhs_sum = 0
        rhs_sum = 0
        for i in range(3):
            # Compute evaluation over public projection
            poly_eval_resp = poly_eval(v_poly, reconstructed_z[i], Q)
            
            # Map structural identities back to non-secret expected outputs
            lhs = poly_eval_resp
            rhs = (v_c * v_outputs[i]) % Q
            
            # Batch checks into single scalar value using challenge variable powers
            lhs_sum = (lhs_sum + (v_rho ** i) * lhs) % Q
            rhs_sum = (rhs_sum + (v_rho ** i) * rhs) % Q

        # Re-inject polynomial trace blinder properties
        rhs_sum = (rhs_sum + v_w) % Q
        
        algebraic_pass = (lhs_sum == rhs_sum)
        print(f"   * Step 2: Linear Vector Projection Identity Pass: {algebraic_pass}")

        return norm_pass and algebraic_pass



"""" 
# =====================================================================
# 4. EXECUTION LOOP
# =====================================================================
if __name__ == "__main__":
    # Create private dummy hidden vector array
    hidden_cls_vector = np.random.randint(-B, B + 1, size=(1024,), dtype=np.int64)
    
    # Initialize architecture engine
    verifier_system = ZKPolynomialVerifier(embedding_dim=1024)
    
    # Prover generates output parameters along with cryptographic proof
    probabilities_dict, runtime_proof = verifier_system.evaluate_and_prove(hidden_cls_vector, degree=4)
    
    # Verifier processes proofs using only public configuration details
    is_valid = verifier_system.verify_proof(runtime_proof)
    
    print(f"\nVerification Results Status: {'✅ SYSTEM ACCEPTED: VALID COMPUTATION TRACE' if is_valid else '❌ REJECTED: COMPROMISED LAYER DATA'}")
"""