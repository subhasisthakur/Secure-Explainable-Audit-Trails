import os
import json
from datetime import datetime

def initialize_audit_logger(file_path: str) -> str:
    """
    Initializes the logging system by verifying the file path 
    and ensuring all parent directories exist.
    """
    # Extract the directory path from the full file path
    directory = os.path.dirname(file_path)
    
    # If a directory structure is provided, ensure it exists
    if directory:
        os.makedirs(directory, exist_ok=True)
        
    print(f"✅ Audit system initialized. Targeting file: {file_path}")
    return file_path

def save_audit_log(audit_payload: dict, file_path: str) -> None:
    """
    Formattially maps the JSON data into a structured OpenTelemetry format 
    and appends it directly to the local log file.
    """

    print('----------------------')
    print(audit_payload)
    print(type(audit_payload))
    print('----------------------')


    # 1. Transform the input into an OpenTelemetry structured log schema
    otel_log_record = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "body": audit_payload['block_hash'],
        "attributes": {
            "kripke.current_state": audit_payload['audit_payload']['kripke_structure_context']["current_state"],
            "kripke.preconditions_satisfied": audit_payload['audit_payload']['kripke_structure_context']["preconditions_satisfied"],
            "kripke.current_outcome": audit_payload['audit_payload']['kripke_structure_context']["current_outcome"],
            "kripke.parent_hash": audit_payload['audit_payload']['kripke_structure_context']["parent_hash"],
            "kripke.in_nodes": audit_payload['audit_payload']['kripke_structure_context']["in_nodes"],    
            "cot.reasoning_steps": audit_payload['audit_payload']["chain_of_thought_steps"]
            #"audit.action_executed": audit_payload["audit_resolution"]["action_executed"],
            #"audit.next_state_candidate": audit_payload["audit_resolution"]["next_state_candidate"],
            #"audit.deadlock_detected": audit_payload["audit_resolution"]["is_deadlock_detected"]
        }
    }
    
    # 2. Append the structured record to the target log file path
    with open(file_path, "a", encoding="utf-8") as file:
        file.write(json.dumps(otel_log_record) + "\n")
        
    print(f"💾 Audit log successfully saved to: {file_path}")


""" 
# --- EXECUTION FLOW ---

# Step 1: Set and initialize your custom file log path
LOG_FILE_PATH = "./logs/kripke_audit_stream.log"
active_log_path = initialize_audit_logger(LOG_FILE_PATH)

# Step 2: Save the data using the initialized file path
save_audit_log(ollama_json_response, file_path=active_log_path)
"""