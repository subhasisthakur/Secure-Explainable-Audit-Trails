import ollama
from Data.process_data import get_process_data_for_zkp
import json
import igraph as ig
import hashlib



table_schema_x = {
  "type": "object",
  "properties": {
    "States": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "name": { "type": "string" },
          "description": { "type": "string" },
          "query": { "type": "string" },      
          "columns": {
            "type": "array",
            "items": { "type": "string" }
          }
        },
        "required": ["name", "description", "columns"]
      }
    },
    "Initial States": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "state": { "type": "string" }
        },
        "required": ["state"]
      }
    },
    "Transitions": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "from_node": { "type": "integer" },
          "to_node": { "type": "integer" },
          "edge_type": { "type": "string" },
          "label": { "type": "string" }
        },
        "required": ["from_node", "to_node", "edge_type", "label"]
      }
    },
    "Labelling Function": {
      "type": "object",
      "additionalProperties": {
        "type": "object",
        "additionalProperties": {
          "type": ["string", "number", "boolean", "null"]
        }
      }
    }
  },
  #"required": ["States", "Initial States", "Transitions", "Labelling Function"]
  "required": ["States", "name", "description", "columns", "Initial States", "Transitions", "Labelling Function"]
}



table_schema = {
  "type": "object",
  "properties": {
    "States": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "name": { "type": "string" },
          "description": { "type": "string" },          
          "currenttask": { "type": "string" },
          "columns": {
            "type": "array",
            "items": { "type": "string" }
          }
        },
        "required": ["name", "description", "currenttask", "columns"]
      }
    },
    "Initial States": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "state": { "type": "string" }
        },
        "required": ["state"]
      }
    },
    "Transitions": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "from_node": { "type": "integer" },
          "to_node": { "type": "integer" },
          "edge_type": { "type": "string" },
          "label": { "type": "string" }
        },
        "required": ["from_node", "to_node", "edge_type", "label"]
      }
    },
    "Labelling Function": {
      "type": "object",
      "additionalProperties": {
        "type": "object",
        "additionalProperties": {
          "type": ["string", "number", "boolean", "null"]
        }
      }
    }
  },
  #"required": ["States", "Initial States", "Transitions", "Labelling Function"]
  "required": ["States", "name", "description", "currenttask", "columns", "Initial States", "Transitions", "Labelling Function"]
}



def get_random_fake_edges(summary,old_kripke,db_schema):

    system_prompt = (
        "You are a process designer." 
        "Analyze the given summary of a process model, an old kripke strcture as set of nodes and edges."
        "Your job is to generate new nodes and edges to augment the old kripke structure to obfuscate reconstruction of the old kripke structure."
        "The new nodes and edges should be created with data to be processed or used or modified or added from various columns from the given db_schema." 
        "1. New nodes and edges may not match the objectives of the process model given in the process summary.\n"
        "2. The augmented kripke structure should keep all nodes and edges of the old kripke structure as it will only add new nodes and edges from these new nodes to the nodes in the old kripke structure.\n"
        "3. Keep the number of nodes in the new kripke structure less than 30.\n"                
        "4. In addition to the kripke structure, produce a map from nodes of each node to column names of the db_schema which will be accessed or modified by the task represented by the node.\n"
        "5. In the 'States' block, in 'Description' field, include the SQL query to be executed as to access these column names of the given db_schema if the task requires only to check existence of certain data in the database. ONLY include the exact query in description field. Do not add additional text and or trailing text in description field.\n"   
        "6. In the above 'Description' field, consider initial states of this process and include the SQL query to add new data to the given db_schema.\n"           
        "7. In the above 'Description' field, consider constraints between two tasks represented as the transitions to include SQL query to possibly add new data to the given db_schema.\n"           
        "8. In the 'States' block, in 'Initial_state', mark it TRUE if the state is an initial state according to the new kripke structure otherwise mark it FALSE.\n"
        "9. In the 'States' block, in 'Description', add empty string if the task in a state does not require access to the database.\n"        
        "10. Output ONLY raw JSON code. Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
    )

    user_prompt = f"Analyze this process model as kripke structure as the nodes and edges and restructure it with new edges and output the new kripke structure. :\n\n{summary, old_kripke,db_schema}"

    response = ollama.generate(
        model='llama3.2',
        system=system_prompt,
        prompt=user_prompt,
        format=table_schema,
    )

    raw_json = response['response'].strip()
    return(raw_json)


def agent_generated_process(summary,nodes,edges):

    correction_prompt = 'None'
    try_again = True
    while try_again == True:
      print('correction',correction_prompt)
      system_prompt = (
          "You are a process designer." 
          "Analyze the given summary of a process model, an old kripke strcture as set of nodes and edges."
          "Generate a new kripke structure by ellaborating it."
          "The new kripke structure should be created with data to be processed or used or modified or added from various columns from the given db_schema." 
          "A Kripke structure consists of four main parts: (1) States (S): Every possible snapshot or configuration the system can be in. (2) Initial States(I): Where the system starts. (3) Transitions(R): The rules or  paths that show how the system moves from one state to another. (4) Labelling Function (L): This is the dictionary. It tells you which properties (atomic propositions) are true in each specific state (e.g., in State A, is_on is true, but is_locked is false)."
          "Ensure generated kripke structure is a weakly connected directed graph."
          "Ensure only edges among pairs of states in the generated kripke structure are included in the generated kripke structure."
          "Ensure only edges only include node indices less than the total number of states."
          "Consider the errors mentioned in {correction_prompt} to revise the outcome"
          "Rules:\n"
          "1. New kripke structure must match the process model given in the process summary.\n"
          "2. Use this JSON schema for transitions: '\{from_node:, to_node:\}'"
          "3. New kripke structure should have a different edge list compared with the old kripke structure.\n"
          "4. New kripke structure should have new set of nodes compared with the old kripke structure.\n" 
          "5. Keep the number of nodes in the new kripke structure less than 30.\n"                
          "6. In the 'Initial_States' block, include state names of the initial states according to the new kripke structure.\n"
          "7. In the 'Transitions' block, ensure that 'from_node' and 'to_node' includes integers from 0 to (number of states -1).\n"        
          "8. In the 'Transitions' block, ensure that 'from_node' and 'to_node' less than the number of states in the 'States' block.\n"                
          "9. In the 'States' block, in 'name' field, include the corresponding state name accroding to the new  kripke structure. Do not add additional text and or trailing text in this field.\n"
          "10. In the 'States' block, in 'currenttask' field, include a description of the task excute at this state of the kripke structure, including precondisitions or dependencies on the tasks executed at the previous steps of the kripke structure. Do not add additional text and or trailing text in this field.\n"
          "11. Output ONLY raw JSON code. Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
      )

      user_prompt = f"Analyze this process model as kripke structure as the nodes and edges and restructure it with new edges and output the new kripke structure. Strictly follow the system prompt. :\n\n{summary, nodes, edges}"

      response = ollama.generate(
          model='llama3.2',
          system=system_prompt,
          prompt=user_prompt,
          format=table_schema,
      )

      raw_json = response['response'].strip()

      correction_prompt = check_kripke(json.loads(raw_json))
      if correction_prompt == 'None':
        try_again = False

    return(raw_json)



def get_random_kripke_y(summary,db_schema):

    corrections = 'None'
    raw_json = ''
    try_again = True
    while try_again == True:
      print('correction',corrections)
      if raw_json == '':
        system_prompt = (
            "You are a process designer." 
            "Analyze the summary of a process model to generate a new kripke structure."
            "The kripke structure should have node labels as tasks which access the database given in the db_schema"
            "A Kripke structure consists of four main parts: (1) States (S): Every possible snapshot or configuration the system can be in. (2) Initial States(I): Where the system starts. (3) Transitions(R): The rules or  paths that show how the system moves from one state to another. (4) Labelling Function (L): This is the dictionary. It tells you which properties (atomic propositions) are true in each specific state (e.g., in State A, is_on is true, but is_locked is false)."
            "Ensure generated kripke structure is a weakly connected directed graph."
            "Rules:\n"
            "1. The kripke structure must match the process model given in the process summary.\n"
            "2. Use this JSON schema for transitions: '\{from_node:, to_node:\}'"
            "3. Keep the number of nodes in the new kripke structure less than 30.\n"
            "4. In the 'States' block, in 'name' field, add a sentence describing the task to be executed at this node of the kripke structure. \n"                   
            "5. In the 'States' block, in 'description' field, add a paragraph describing the task to be executed at this node of the kripke structure. It should include dependencies with the tasks on previous nodes (who are incoming neighbours) of the kripke structure.\n"                   
            "6. In the 'States' block, in `columns' field add the column names of the db_schema which will be accessed or modified by the task represented by the node.\n"
            "7. In the 'States' block, in `query' field add the query to be sent to the database to access or modify the column names included in the columns field.\n"
            "8. In the 'Initial_States' block, include state names of the initial states according to the new kripke structure. Use the complete state name of State blocks to fill the initial state names.\n"
            "9. In the 'Transitions' block, ensure that 'from_node' and 'to_node' includes integers from 0 to (number of states -1).\n"        
            "10. Output ONLY raw JSON code. Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
        )
      else:
        system_prompt = (
            "You are a process designer."  
            "Correct this process model according to the given suggestions given in '\{corrections}\' "
            "Rules:\n"
            "1. Keep the number of nodes in the new kripke structure less than 30.\n"
            "2. In the 'States' block, in 'name' field, add a sentence describing the task to be executed at this node of the kripke structure. \n"                   
            "3. In the 'States' block, in 'description' field, add a paragraph describing the task to be executed at this node of the kripke structure. It should include dependencies with the tasks on previous nodes (who are incoming neighbours) of the kripke structure.\n"                   
            "4. In the 'States' block, in `columns' field add the column names of the db_schema which will be accessed or modified by the task represented by the node.\n"
            "5. In the 'States' block, in `query' field add the query to be sent to the database to access or modify the column names included in the columns field.\n"
            "6. In the 'Initial_States' block, include state names of the initial states according to the new kripke structure.\n"
            "7. In the 'Transitions' block, ensure that 'from_node' and 'to_node' includes integers from 0 to (number of states -1).\n"        
            "8. Output ONLY raw JSON code. Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
        )

      user_prompt = f"Generate a process model as a kripke structure that strictly follow the system prompt. :\n\n{summary,db_schema}"

      response = ollama.generate(
          model='llama3.2',
          system=system_prompt,
          prompt=user_prompt,
          format=table_schema_x,
      )

      raw_json = response['response'].strip()

      corrections = check_kripke(json.loads(raw_json))
      if corrections == '':
        try_again = False

    return(raw_json)



def get_random_kripke_x(summary,nodes,edges,db_schema):

    corrections = 'None'
    raw_json = ''
    try_again = True
    while try_again == True:
      print('correction',corrections)
      if raw_json == '':
        system_prompt = (
            "You are a process designer." 
            "Analyze the given summary of a process model, an old kripke strcture as set of nodes and edges."
            "Generate a new kripke structure by ellaborating it."
            "The new kripke structure should be created with data to be processed or used or modified or added from various columns from the given db_schema." 
            "A Kripke structure consists of four main parts: (1) States (S): Every possible snapshot or configuration the system can be in. (2) Initial States(I): Where the system starts. (3) Transitions(R): The rules or  paths that show how the system moves from one state to another. (4) Labelling Function (L): This is the dictionary. It tells you which properties (atomic propositions) are true in each specific state (e.g., in State A, is_on is true, but is_locked is false)."
            "Ensure generated kripke structure is a weakly connected directed graph."
            "Ensure only edges among pairs of states in the generated kripke structure are included in the generated kripke structure."
            "STRICTLY Ensure only edges only include node indices less than the total number of states."
            "Rules:\n"
            "1. New kripke structure must match the process model given in the process summary.\n"
            "2. Use this JSON schema for transitions: '\{from_node:, to_node:\}'"
            "3. New kripke structure should have a different edge list compared with the old kripke structure.\n"
            "4. New kripke structure should have new set of nodes compared with the old kripke structure.\n" 
            "4. Keep the number of nodes in the new kripke structure less than 30.\n"                
            "5. In addition to the kripke structure, produce a map from nodes of each node to column names of the db_schema which will be accessed or modified by the task represented by the node.\n"
            "6. In the 'States' block, in 'description' field, include the SQL query to be executed as to access these column names of the given db_schema if the task requires only to check existence of certain data in the database. ONLY include the exact query in description field. Do not add additional text and or trailing text in description field. Otherwise, if the task requires to update certain data in the database, include the correspnding SQL query to update data in the description field. Finnaly, if the task does not need to access the database then only include a textual description of the task into the description field. \n"   
            "7. In the 'Initial_States' block, include state names of the initial states according to the new kripke structure.\n"
            "8. In the 'Transitions' block, ensure that 'from_node' and 'to_node' includes integers from 0 to (number of states -1).\n"        
            "9. In the 'Transitions' block, ensure that 'from_node' and 'to_node' less than the number of states in the 'States' block.\n"                
            "10. In the 'States' block, in 'name' field, include the corresponding state name accroding to the new  kripke structure. Do not add additional text and or trailing text in this field.\n"
            "11. In the 'States' block, in 'currenttask' field, include a description of the task excute at this state of the kripke structure, including precondisitions or dependencies on the tasks executed at the previous steps of the kripke structure.\n"
            "12. Populate all fields in the given table_schema in the response. \n"
            "13. Output ONLY raw JSON code. Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
        )
      else:
        system_prompt = (
            "You are a process designer." 
            "consider the process model given in '\{raw_json}\'. Correct this process model according to the given '\{corrections}\' "
            "Rules:\n"
            "1. Follow the instructions given in the '\{corrections}\'. "
            "2. Populate all fields in the given table_schema in the response. \n"
            "3. Output ONLY raw JSON code. Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
        )

      user_prompt = f"Analyze this process model as kripke structure as the nodes and edges and restructure it with new edges and output the new kripke structure. Strictly follow the system prompt. :\n\n{summary, nodes, edges,db_schema}"

      response = ollama.generate(
          model='llama3.2',
          system=system_prompt,
          prompt=user_prompt,
          format=table_schema,
      )

      raw_json = response['response'].strip()

      corrections = check_kripke(json.loads(raw_json))
      if corrections == '':
        try_again = False

    return(raw_json)


def check_kripke(new_process):
    error = ""
    state_names = []
    state_description = []
    print(new_process)
    
    States = new_process["States"]

    for item in States:
        state_names.append(item["name"])
        state_description.append(item["description"])

    edges = new_process["Transitions"]
    adjm = []
    for i in range(len(state_names)):
      adjm.append([0]*len(state_names))

    for item in edges:
        v_1 = item["from_node"]
        v_2 = item["to_node"]
        if v_1 >= len(state_names) or v_2 >= len(state_names):
          error = "Reproduce the kripke structure such that `from_node' and `to_node' in the `Transitions' block is less than the total number of states."
        else:
          adjm[v_1][v_2] = 1

    g = ig.Graph.Adjacency(adjm, mode="directed")
    is_weakly_connected = g.is_connected(mode="weak")
    if is_weakly_connected == False:
      error = error + ' '+ 'Reproduce the kripke structure as a weakly connected directed graph. In a weakly connected directed graph, each node has at least one incoming or outgoing edge. Redesign the edge list to make it a weakly connected graph.'
  
    for description in state_description:
      if description == '':
        error = error+ ' ' + 'Reproduce the kripke structure with description field as a description of the task. Ellaborate the task description based on overall kripke structure as why this task is needed to be executed based on the previous and next tasks of the kripke structure.'

    for name in state_names:
      if name == '':
        error = error+ ' ' + 'Reproduce the kripke structure with name field as a short sentence of the task.'

    return error

def get_orgiginal_process(process_id):

    node_df, edge_df = get_process_data_for_zkp(process_id)


    nodes = node_df['id']
    node_label = node_df['label']


    filtered_nodes = [item for item in nodes if item]
    filtered_node_labels_1 = [item for item in node_label if item]


    filtered_node_labels_2 = []

    for str_1 in filtered_node_labels_1:
        str_2 = str_1.replace("\n", ' ')
        filtered_node_labels_2.append(str_2)

    def clean_node(str_1):
        start = str_1.find("(")
        end = str_1.find(")")
        if start != -1 and end != -1:
            clean = str_1[:start] + str_1[end+1:]
        return clean

    filtered_node_labels = []


    for item in filtered_node_labels_2:
        filtered_node_labels.append(clean_node(item).rstrip().replace("  ", " "))
    adjacency_matrix = []

    for i in range(len(edge_df['from_node'])):
        adjacency_matrix.append([0]*len(edge_df['from_node']))

    for i in range(len(edge_df['from_node'])):
        v_1 = edge_df['from_node'][i]
        v_2 = edge_df['to_node'][i]
        id_1 = filtered_nodes.index(v_1)
        id_2 = filtered_nodes.index(v_2)
        adjacency_matrix[id_1][id_2] = 1

    return filtered_node_labels,adjacency_matrix



def get_new_process_x(summary, db_schema,filtered_node_labels,adjacency_matrix):

    another_process = get_random_kripke_x(summary,filtered_node_labels,adjacency_matrix,db_schema)

    return(another_process)




kripke_audit_schema = {
  "type": "object",
  "properties": {
    "kripke_structure_context": {
      "type": "object",
      "properties": {
        "current_state": { "type": "string" },
        "preconditions_satisfied": { "type": "array", "items": { "type": "string" } },
        "current_outcome": { "type": "string" }
      },
      "required": ["previous_state", "current_state", "preconditions_satisfied"]
    },
    "state_execution": {
      "type": "object",
      "properties": {
        "current_state_objective": { "type": "string" },
        "evaluated_parameters": { "type": "object", "additionalProperties": { "type": "string" } }
      },
      "required": ["current_state_objective", "evaluated_parameters"]
    },
    "chain_of_thought_steps": { "type": "array", "items": { "type": "string" } },
    "audit_resolution": {
      "type": "object",
      "properties": {
        "action_executed": { "type": "string" },
        "next_state_candidate": { "type": "string" },
        "is_deadlock_detected": { "type": "boolean" },
        "human_readable_justification": { "type": "string" }
      },
      "required": ["action_executed", "next_state_candidate", "is_deadlock_detected", "human_readable_justification"]
    }
  },
  "required": ["kripke_structure_context", "state_execution", "chain_of_thought_steps", "audit_resolution"]
}


CoT_schema = {
  "$schema": "https://json-schema.org",
  "title": "StructuredChainOfThoughtSchema",
  "description": "A structured timeline tracking detailed metrics for each AI reasoning step.",
  "type": "object",
  "required": ["agent_id", "thought_steps"],
  "properties": {
    "agent_id": {
      "type": "string",
      "description": "Identifier of the AI agent executing the thoughts."
    },
    "thought_steps": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["step_number", "thought", "confidence_score"],
        "additionalProperties": False,
        "properties": {
          "step_number": {
            "type": "integer",
            "minimum": 1,
            "description": "The sequential order index of this reasoning step."
          },
          "thought": {
            "type": "string",
            "minLength": 1,
            "description": "The natural language reasoning or logic evaluated by the agent."
          },
          "confidence_score": {
            "type": "number",
            "minimum": 0.0,
            "maximum": 1.0,
            "description": "The model's self-assessed certainty score for this reasoning step."
          },
          "tool_intent": {
            "type": "string",
            "description": "Optional name of an external tool the agent decided it needs to invoke next."
          }
        }
      }
    }
  }
}



def generate_signed_audit_block(context, cot_steps):
    """
    Populates the Kripke data blocks, hashes the sub-schema, 
    and packages it into the primary OpenTelemetry valid container.
    """
    
    # 1. Populate the raw sub-schema container data safely
    sub_schema_payload = {
        "kripke_structure_context": context,
        "chain_of_thought_steps": cot_steps,
    }
    
    print('++++++++++++++++++++++++')
    print(sub_schema_payload)
    print('++++++++++++++++++++++++')


    # 2. Serialize into a rigid deterministic string format (No spaces, sorted keys)
    # This prevents minor text differences from changing your hash calculation
    deterministic_bytes = json.dumps(
        sub_schema_payload, 
        sort_keys=True, 
        separators=(',', ':')
    ).encode('utf-8')
    
    # 3. Generate the SHA-256 Checksum Hex
    calculated_hash = hashlib.sha256(deterministic_bytes).hexdigest()
    
    # 4. Construct and return the absolute master schema envelope
    master_document = {
        "block_hash": calculated_hash,
        "audit_payload": sub_schema_payload
    }
    
    print('master',master_document)

    return master_document


#new_process,state_names[state],state_description[state],state_query[state],in_neighbors_name,in_neighbors_description,in_neighbors_hash


def get_cot_at_node(new_process,state_names,state_description,state_query,in_neighbors_name,in_neighbors_description,in_neighbors_hash):

  structured_prompt = (
  "Solve the following problem step-by-step." 
  "First, break down the problem and show your reasoning logic clearly." 
  "Finally, provide the absolute final answer."
  "Rules:\n"         
   "1. Output ONLY raw JSON code. Do not include '\n'.Do not include markdown wraps (like ```json), introduction, or trailing text.\n"
   "2. Do NOT use any newline characters (\\n)."
  )
  user_prompt = f"Analyse the task description given in 'state_description' for the given process model 'new_process' described as a kripke structure to generate a chain of thought on why the query given in `state_query' should be the outcome of this task. Consider the precoditions as description of tasks in previous states given in 'in_neighbors_description' to explain why this task can be executed considering theese previous tasks are already executed.:\n\n{new_process,state_names,state_description,state_query,in_neighbors_name,in_neighbors_description,in_neighbors_hash}"
  response = ollama.generate(
      model='llama3.2',
      system=structured_prompt,
      prompt=user_prompt,
      format=CoT_schema,
      )
  cot_response_1 = response['response']

  cot_response = cot_response_1.replace('\\n', '').replace('\\', '').replace('\n', '')

  block_context = {
        "current_state": state_description,
        "preconditions_satisfied": in_neighbors_description,
        "current_outcome": state_query,
        "parent_hash": in_neighbors_hash,
        "in_nodes": in_neighbors_name,
        "current_name" : state_names
    }
    
    
  block_cot = {
   "COT": cot_response, 
  }    

  print('COT',cot_response)
  
    # Compile data, run hash routines, and build the master envelope
  final_telemetry_packet = generate_signed_audit_block(
        block_context,
        block_cot        
    )


  return final_telemetry_packet





















