import json
import os

LOG_FILE_PATH = "./logs/kripke_audit_stream_d.log"


def get_log_graph(LOG_FILE_PATH):
    # Data structures to track mapping arrays
    unique_hashes = []
    hash_to_id = {}
    parent_relationships = []

    # 1. Parse log stream to extract structural signatures
    if not os.path.exists(LOG_FILE_PATH):
        print(f"Error: Log file not found at {LOG_FILE_PATH}")
    else:
        with open(LOG_FILE_PATH, "r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue

                try:
                    log_entry = json.loads(line)
                    node_hash = log_entry.get("body")
                    
                    # Filter out raw line fragments or trailing noise
                    if not node_hash or len(node_hash) != 64:
                        continue
                    
                    # Record chronological presence to assign numeric IDs
                    if node_hash not in unique_hashes:
                        unique_hashes.append(node_hash)
                        
                    attributes = log_entry.get("attributes", {})
                    parent_hashes = attributes.get("kripke.parent_hash", [])
                    
                    for p_hash in parent_hashes:
                        if p_hash:
                            parent_relationships.append((p_hash, node_hash))
                            
                except json.JSONDecodeError:
                    continue

        # 2. Build explicit sequential integer mapping dictionary index lookup tables
        for index, h_string in enumerate(unique_hashes):
            hash_to_id[h_string] = index

        # 3. Instantiate base adjacency dictionary mapping configurations
        num_nodes = len(unique_hashes)
        dag_edges = {i: [] for i in range(num_nodes)}

        # 4. Populate forward-pointing dependency vectors (Parent -> Child arrays)
        for p_hash, c_hash in parent_relationships:
            if p_hash in hash_to_id and c_hash in hash_to_id:
                parent_id = hash_to_id[p_hash]
                child_id = hash_to_id[c_hash]
                
                # Avoid duplicate dependency tracking arrays
                if child_id not in dag_edges[parent_id]:
                    dag_edges[parent_id].append(child_id)

        # --- Print Structured Output Format ---
        print(f"DAG_EDGES = {{")
        for node_idx, edge_list in dag_edges.items():
            # Look up names for functional comment annotation if necessary
            comment_str = ""
            if node_idx == num_nodes - 1:
                comment_str = f"  # Node {node_idx} depends on previous process sequences"
                
            print(f"    {node_idx}: {sorted(edge_list)},{comment_str}")
    print(f"}}")
    print(f"NUM_NODES = {num_nodes}")
    return dag_edges,num_nodes


def get_log_data(LOG_FILE_PATH):

    if not os.path.exists(LOG_FILE_PATH):
        print(f"Error: Log file not found at {LOG_FILE_PATH}")
    else:
        with open(LOG_FILE_PATH, "r", encoding="utf-8") as file:
            for iteration, line in enumerate(file, 1):
                line = line.strip()
                # Skip empty lines or trailing truncated stream fragments
                if not line or line.endswith("ae6672a2489119594fc01048733df"):
                    continue

                try:
                    # Parse the log row entry
                    log_entry = json.loads(line)
                    attributes = log_entry.get("attributes", {})
                    
                    # 1. Extract Targeted Kripke Attributes
                    current_state = attributes.get("kripke.current_state")
                    preconditions_satisfied = attributes.get("kripke.preconditions_satisfied")
                    current_outcome = attributes.get("kripke.current_outcome")
                    
                    # 2. Extract and Parse the Nested CoT reasoning steps string
                    cot_wrapper = attributes.get("cot.reasoning_steps", {})
                    cot_raw_string = cot_wrapper.get("COT")
                    
                    reasoning_steps = []
                    if cot_raw_string:
                        try:
                            cot_data = json.loads(cot_raw_string)
                            thought_steps = cot_data.get("thought_steps", [])
                            # Extract the string text from each individual thought step
                            reasoning_steps = [
                                step.get("thought", "") for step in thought_steps if step.get("thought")
                            ]
                        except json.JSONDecodeError:
                            reasoning_steps = ["Error: Malformed nested COT JSON string structure."]

                    # --- Output Cleanly Extracted Iteration Data ---
                    print(f"█" * 70)
                    print(f"📊 LOG ITERATION ROW #{iteration}")
                    print(f"█" * 70)
                    print(f"🔹 CURRENT STATE            : {current_state}")
                    print(f"🔹 PRECONDITIONS SATISFIED  : {preconditions_satisfied}")
                    print(f"🔹 CURRENT OUTCOME          : {current_outcome}")
                    print(f"🔹 REASONING STEPS (CoT)   :")
                    
                    if reasoning_steps:
                        for idx, step_text in enumerate(reasoning_steps, 1):
                            print(f"   [{idx:02d}] {step_text}")
                    else:
                        print("   (No reasoning steps found for this entry)")
                    print("\n")

                except json.JSONDecodeError:
                    print(f"⚠️ Warning: Skipping malformed raw JSON string at line index {iteration}.\n")


dag_edges, num_nodes = get_log_graph(LOG_FILE_PATH)
print(dag_edges)
print(num_nodes)
#get_log_data(LOG_FILE_PATH)

