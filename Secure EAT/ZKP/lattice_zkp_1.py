import numpy as np
import secrets

# =====================================================================
# 1. PARAMETERS (Toy setup optimized for clarity)
# =====================================================================
DEGREE = 64      # Degree bound of the polynomial (N-1)
Q = 8380417      # Modulus (a large prime)
B = 5            # Secret polynomial coefficient bound (very short)
GAMMA = 500000   # Masking bound (much larger to obscure the secret)

def sample_short_polynomial(degree, bound):
    """Samples random integer coefficients uniformly between [-bound, bound]."""
    return np.array([secrets.randbelow(2 * bound + 1) - bound for _ in range(degree)], dtype=np.int64)

def get_evaluation_vector(x_point, degree, modulus):
    """Generates the evaluation row vector: [1, x, x^2, ..., x^(N-1)] mod Q."""
    vec = np.zeros(degree, dtype=np.int64)
    current = 1
    for i in range(degree):
        vec[i] = current
        current = (current * x_point) % modulus
    return vec

# =====================================================================
# 2. SETUP & STATEMENT GEN (P(x) = y)
# =====================================================================
# The Secret Polynomial P(X) owned by the Prover
secret_poly = sample_short_polynomial(DEGREE, B)

# Public execution environment
public_x = 42
eval_vector = get_evaluation_vector(public_x, DEGREE, Q)

# Public Evaluation Result: y = P(x) mod Q
public_y = int(np.dot(eval_vector, secret_poly) % Q)

print("--- STATEMENT TO PROVE ---")
print(f"Secret Poly P(X) coefficients (first 5): {secret_poly[:5]}")
print(f"Public Evaluation Point (x): {public_x}")
print(f"Public Claim: P({public_x}) = {public_y} (mod {Q})\n")


# =====================================================================
# 3. ZERO-KNOWLEDGE PROOF OF EVALUATION
# =====================================================================
def run_evaluation_proof():
    print("--- PROTOCOL START ---")
    attempts = 0
    
    while True:
        attempts += 1
        
        # --- STEP 1: COMMITMENT (Prover) ---
        # Prover samples a secret masking polynomial Y(X) with large coefficients
        masking_poly = sample_short_polynomial(DEGREE, GAMMA)
        
        # Prover computes commitment: commitment_w = Y(x) mod Q
        commitment_w = int(np.dot(eval_vector, masking_poly) % Q)
        
        # --- STEP 2: CHALLENGE (Verifier) ---
        # Verifier challenges the prover with a tiny scalar
        challenge_c = secrets.randbelow(3) - 1  # Challenge space: {-1, 0, 1}
        
        # --- STEP 3: RESPONSE & REJECTION SAMPLING (Prover) ---
        # Prover computes response polynomial: Z(X) = c * P(X) + Y(X)
        response_z = challenge_c * secret_poly + masking_poly
        
        # REJECTION SAMPLING:
        # To guarantee zero-knowledge, we must drop responses near the edge bounds.
        # This erases any geometric correlation to the secret polynomial 'P(X)'.
        if np.max(np.abs(response_z)) >= (GAMMA - challenge_c * B):
            # Out of bounds! Reject to prevent information leakage.
            continue
            
        # --- STEP 4: VERIFICATION (Verifier) ---
        # Verifier checks two conditions on the response:
        
        # Check A: Norm restriction (Is the response polynomial short enough?)
        norm_check = np.max(np.abs(response_z)) < GAMMA
        
        # Check B: Evaluation consistency (Does Z(x) == c * y + w mod Q?)
        # Since Z(X) = c*P(X) + Y(X), evaluating at 'x' must scale cleanly.
        z_evaluation = int(np.dot(eval_vector, response_z) % Q)
        expected_evaluation = (challenge_c * public_y + commitment_w) % Q
        evaluation_check = (z_evaluation == expected_evaluation)
        
        print(f"Protocol completed on attempt #{attempts}")
        print(f"Response Z(X) max coefficient: {np.max(np.abs(response_z))}")
        print(f"Norm constraint passed: {norm_check}")
        print(f"Evaluation relationship passed: {evaluation_check}")
        
        return norm_check and evaluation_check

# Execute protocol
proof_valid = run_evaluation_proof()
print(f"\nVerification Result: {'✅ PROOF VALID' if proof_valid else '❌ PROOF INVALID'}")







