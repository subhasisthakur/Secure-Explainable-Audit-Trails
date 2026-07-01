import json
import os
from Audit.COT_audit_4 import MultiStepPolynomialVerifier

LOG_FILE_PATH = "./logs/kripke_audit_stream_d.log"

verifier =  MultiStepPolynomialVerifier()


if not os.path.exists(LOG_FILE_PATH):
    print(f"Error: Log file not found at {LOG_FILE_PATH}")
else:
    context = ''
    with open(LOG_FILE_PATH, "r", encoding="utf-8") as file:
        for iteration, line in enumerate(file, 1):
            line = line.strip()
            if not line:
                continue

            try:
                # Parse the log row entry
                log_entry = json.loads(line)
                
                # 1. Extract Body (Hex String)
                body_hex = log_entry.get("body")
                
                # Access the attributes container
                attributes = log_entry.get("attributes", {})
                
                # 2. Extract Individual Target Attributes
                current_state = attributes.get("kripke.current_state")
                preconditions = attributes.get("kripke.preconditions_satisfied")
                current_outcome = attributes.get("kripke.current_outcome")
                
                # 3. Handle Nested cot.reasoning_steps
                cot_wrapper = attributes.get("cot.reasoning_steps", {})
                cot_raw_string = cot_wrapper.get("COT")
                
                # Initialize variables for the step breakdown
                agent_id = None
                extracted_steps = []
                
                if cot_raw_string:
                    cot_data = json.loads(cot_raw_string)
                    agent_id = cot_data.get("agent_id")
                    thought_steps = cot_data.get("thought_steps", [])
                    
                    # Store clean dictionary versions of each thought step
                    for step in thought_steps:
                        extracted_steps.append({
                            "Step num": step.get("step_number"),
                            "thought": step.get("thought"),
                            "score": step.get("confidence_score")
                        })

                # --- Output Extracted Iteration Data ---
                print(f"=== ITERATION {iteration} ===")
                #print(f"BODY (HEX)      : {body_hex}")
                #print(f"CURRENT STATE   : {current_state}")
                #print(f"PRECONDITIONS   : {preconditions}")
                #print(f"CURRENT OUTCOME : {current_outcome}")
                #print(f"REASONING STEPS : {extracted_steps}")

                context = 'previous context was ' + context + 'CURRENT STATE is ' + str(current_state) + 'PRECONDITIONS are ' + str(preconditions) + 'CURRENT OUTCOME is ' + str(current_outcome)

                print('context',context)
                
                print(verifier.verify_multi_step_cot(context, extracted_steps, 0.5))

            except json.JSONDecodeError:
                print(f"Error: Line {iteration} contains invalid JSON formatting. Skipping.\n")
