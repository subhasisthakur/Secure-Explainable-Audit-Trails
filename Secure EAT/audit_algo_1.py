import json
import os
import sys
import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer
import math
from ZKP.lattice_zkp_new_1 import ZKPolynomialVerifier
import time
np.math = math 


# ======================================================================
# 1. POLYNOMIAL VERIFIER CLASS WITH NUMPY POLY1D ENGINE
# ======================================================================
class MultiStepPolynomialVerifier:
    def __init__(self, model_name: str = "cross-encoder/nli-deberta-v3-large"):
        print(f"Initializing DeBERTa Model: {model_name}...")
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_name, 
            output_hidden_states=True
        )
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)
        self.model.eval()

        # Extract classification head weights
        classifier_layer = self.model.classifier
        with torch.no_grad():
            self.W = classifier_layer.weight.cpu().numpy()  # Shape: (3, 1024)
            self.b = classifier_layer.bias.cpu().numpy()    # Shape: (3,)
            
        self.labels = ["contradiction", "entailment", "neutral"]

    def extract_cls_embedding(self, premise: str, hypothesis: str) -> np.ndarray:
        inputs = self.tokenizer(premise, hypothesis, return_tensors="pt", truncation=True)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad():
            outputs = self.model(**inputs)
            final_layer = outputs.hidden_states[-1]
            cls_vector = final_layer[0, 0, :].cpu().numpy()
        return cls_vector

    def evaluate_polynomial_probabilities(self, h_cls: np.ndarray, degree: int = 4) -> dict:
        print("\n  ================================================================")
        print("  EXECUTING NUMPY POLY1D TAYLOR APPROXIMATION PIPELINE")
        print("  ================================================================")
        
        # --- INPUT VECTOR TRACKING ---
        print(f"  [INPUT] Hidden CLS Vector (h_cls) Shape : {h_cls.shape}")
        print(f"  [INPUT] Projection Weight (W) Shape     : {self.W.shape}")
        print(f"  [INPUT] Target Bias Vector (b)          : {self.b}")
        
        # Step 1: Linear projection: z = h * W^T + b
        logits = np.dot(self.W, h_cls) + self.b
        print(f"  [STEP 1 OUTPUT] Input Logit Vector (z)  : {logits}")
        
        # Step 2: Define and evaluate the Taylor Expansion via np.poly1d
        # Taylor series for e^z up to degree N: 1 + z + z^2/2! + z^3/3! + ... + z^N/N!
        # np.poly1d expects coefficients ordered from highest degree down to constant term: [1/N!, ..., 1/2!, 1.0, 1.0]
        coefficients = []
        factorial = 1.0
        for d in range(degree, 0, -1):
            # Calculate factorial for the specific degree element
            factorial = float(np.math.factorial(d))
            coefficients.append(1.0 / factorial)
        coefficients.append(1.0)  # Linear term coefficient (z^1 / 1)
        coefficients.append(1.0)  # Constant term coefficient (z^0 / 1)
        
        # Construct the formal 1D polynomial object
        taylor_poly = np.poly1d(coefficients)
        
        print("\n  [SYMBOLIC EQUATION] Constructed Taylor Polynomial Expression:")
        print(taylor_poly)
        
        # Step 3: Evaluate each individual scalar logic component through the polynomial function
        poly_terms = []
        print("\n  [STEP 2 EVALUATION] Passing Scalar Inputs into Polynomial Function:")
        for idx, z_val in enumerate(logits):
            # Evaluate using the poly1d instance directly as a function
            evaluated_term = taylor_poly(z_val)
            poly_terms.append(evaluated_term)
            print(f"    * Label: {self.labels[idx]:13} | Input z: {z_val:8.4f} -> Poly Output: {evaluated_term:.4f}")
        
        # Step 4: Compute normalized fraction probabilities
        poly_terms = np.array(poly_terms)
        probabilities = poly_terms / np.sum(poly_terms)
        
        scores = {self.labels[i]: float(probabilities[i]) for i in range(3)}
        scores["prediction"] = self.labels[np.argmax(logits)]
        
        print(f"\n  [FINAL OUTPUT] Mapped Softmax Probabilities: {scores}")
        print("  ================================================================\n")
        return scores

    def verify_multi_step_cot(self, initial_context: str, cot_steps: list, neutral_threshold: float = 0.5) -> dict:
        accumulated_premise = initial_context
        history = []
        
        print(f"\n RUNNING POLYNOMIAL CHAIN VERIFICATION")

        for idx, step in enumerate(cot_steps):
            step_num = idx + 1
            print(f"Evaluating Step {step_num}: \"{step[:60]}...\"")
            
            h_cls = self.extract_cls_embedding(accumulated_premise, step)

            verifier_system = ZKPolynomialVerifier(embedding_dim=1024)
    
            # Prover generates output parameters along with cryptographic proof
            probabilities_dict, runtime_proof = verifier_system.evaluate_and_prove(h_cls, degree=4)
            
            # Verifier processes proofs using only public configuration details
            is_valid = verifier_system.verify_proof(runtime_proof)
            print(probabilities_dict)
            print(f"\nVerification Results Status: {'✅ SYSTEM ACCEPTED: VALID COMPUTATION TRACE' if is_valid else '❌ REJECTED: COMPROMISED LAYER DATA'}")

        return {"success": True, "failed_at_step": None, "history": history, "final_premise": accumulated_premise}


# ======================================================================
# 2. STREAMING LOG PROCESSOR & RUNTIME LOOP
# ======================================================================
LOG_FILE_PATH = "./logs/kripke_audit_stream_d.log"

if not os.path.exists(LOG_FILE_PATH):
    print(f"Error: Log file path target missing: {LOG_FILE_PATH}")
else:
    verifier = MultiStepPolynomialVerifier()
    recursive_global_context = "System Audit Stream Bootstrap Initiated."
    all_execution_time = []
    with open(LOG_FILE_PATH, "r", encoding="utf-8") as file:
        for iteration, line in enumerate(file, 1):
            line = line.strip()
            if not line or line.endswith("ae6672a2489119594fc01048733df"): 
                continue

            try:
                log_entry = json.loads(line)
                attributes = log_entry.get("attributes", {})
                
                current_state = attributes.get("kripke.current_state", "")
                preconditions = attributes.get("kripke.preconditions_satisfied", [])
                current_outcome = attributes.get("kripke.current_outcome", "")
                
                if isinstance(preconditions, list):
                    preconditions_str = " | ".join(str(p) for p in preconditions) if preconditions else "None"
                else:
                    preconditions_str = str(preconditions)

                local_kripke_context = (
                    f"Current State: {current_state} | "
                    f"Preconditions Satisfied: [{preconditions_str}] | "
                    f"Current Outcome: {current_outcome}"
                )

                current_evaluation_context = (
                    f"Historical Context: {recursive_global_context} \n "
                    f"Local Node Info: {local_kripke_context}"
                )

                cot_wrapper = attributes.get("cot.reasoning_steps", {})
                cot_raw_string = cot_wrapper.get("COT")
                
                cot_steps_list = []
                if cot_raw_string:
                    try:
                        cot_data = json.loads(cot_raw_string)
                        thought_steps = cot_data.get("thought_steps", [])
                        cot_steps_list = [step.get("thought", "") for step in thought_steps if step.get("thought")]
                    except json.JSONDecodeError:
                        continue

                if not cot_steps_list:
                    continue

                print(f"\n" + "█"*80)
                print(f"ITERATION EVENT FOR BLOCK ROW #{iteration}")
                print(f""*80)
                start_time = time.perf_counter()
                execution_result = verifier.verify_multi_step_cot(
                    initial_context=current_evaluation_context,
                    cot_steps=cot_steps_list,
                    neutral_threshold=0.45
                )
                end_time = time.perf_counter()
                # Calculate and display execution time
                execution_time = end_time - start_time
                print(f"Execution time: {execution_time:.6f} seconds")
                all_execution_time.append(execution_time)

            except json.JSONDecodeError:
                pass
        print('all time',all_execution_time)


