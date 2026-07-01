
import random
import string
import igraph as ig
import matplotlib.pyplot as plt
import json
from typing import Dict, Any
from opentelemetry._logs import set_logger_provider, get_logger
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import SimpleLogRecordProcessor, ConsoleLogExporter
from opentelemetry.sdk.resources import Resource
from Audit.trace_1 import initialize_audit_logger,save_audit_log
from Agent.agent_functions import *
from Data.generate_DB import *

db_schema = ''
filtered_node_labels = []
adjacency_matrix = []
process_id = 5

def get_adj_matrix(states,node_1,node_2):
    n = len(states) 
    adj_mat = []
    for i in range(n):
        adj_mat.append([0]*n)
    for x in range(len(node_1)):
        id_1 = states.index(node_1[x])
        id_2 = states.index(node_2[x])
        adj_mat[id_1][id_2] = 1

    return(adj_mat)



def set_data(node_df, edge_df):
        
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

    #node_df, edge_df = get_process_data_for_zkp(process_id)
    #summary = generate_summary_x(node_df,edge_df)

    return filtered_node_labels,adjacency_matrix


def process_simulation(new_process,LOG_FILE_PATH):
    state_names = []
    state_query = []
    state_description = []
    init_states = []

    States = new_process["States"]

    for item in States:
        state_names.append(item["name"])
        state_query.append(item["query"])
        state_description.append(item["description"])

    state_hash = ['hash'] * len(state_names)

    init_state = new_process["Initial States"]
    for item in init_state:
        init_states.append(item["state"])

    edges = new_process["Transitions"]
    print(state_names)
    print(state_query)

    adjacency_matrix = []
    for i in range(len(state_names)):
        adjacency_matrix.append([0]*len(state_names))
    
    for item in edges:
        v_1 = item["from_node"]
        v_2 = item["to_node"]
        adjacency_matrix[v_1][v_2] = 1

    g = ig.Graph.Adjacency(adjacency_matrix, mode="directed")
    init_state_1 = str(init_states[0])
    current_state_1 = state_names.index(str(init_state_1))
    current_state = []
    current_state.append(current_state_1)

    stop_condition = False
    diameter  = g.diameter()
    n_steps = 0
    while stop_condition == False:
        n_steps = n_steps + 1
        next_current_states = []
        for state in current_state:
            in_neighbors = g.neighbors(vertex=state, mode="in")
            in_neighbors_name = []            
            in_neighbors_description = []
            in_neighbors_hash = []
            
            if len(in_neighbors)>0:
                for neighbor in in_neighbors:
                    in_neighbors_description.append(state_description[neighbor])
                    in_neighbors_name.append(state_names[neighbor])
                    in_neighbors_hash.append(state_hash[neighbor])

            query = state_query[state]

            print('-'*40)
            print(state_names[state],state_description[state],state_query[state],in_neighbors_name,in_neighbors_description)
            print('-'*40)

            ollama_json_response = get_cot_at_node(new_process,state_names[state],state_description[state],state_query[state],in_neighbors_name,in_neighbors_description,in_neighbors_hash)
            print(type(ollama_json_response))
            state_hash[state] = ollama_json_response['block_hash']
            #emit_kripke_cot_audit_log(ollama_json_response)
            #save_audit_log(json.loads(ollama_json_response), file_path=active_log_path)
            save_audit_log(ollama_json_response, file_path=LOG_FILE_PATH)

            clean_query = query.replace("\n","")
            if len(clean_query)>0:
                print('execute query')
            out_neighbors = g.neighbors(vertex=state, mode="out")
            for o_neighbour in out_neighbors:
                    next_current_states.append(o_neighbour)
        
        current_state = next_current_states
        if len(current_state) == 0:
            stop_condition = True
            print('finished')
        if n_steps >= diameter:
            stop_condition = True
            print('finished')
                



def generate_random_string(length):
    characters = string.ascii_letters + string.digits
    return ''.join(random.choices(characters, k=length))



def generate_log(new_process,log_file):

    #db_schema,filtered_node_labels,adjacency_matrix = set_data(node_df, edge_df,summary,db_name)
    #new_process = get_new_process_x(summary, db_schema,filtered_node_labels,adjacency_matrix)
    #print('finished 1')
    #print(json.loads(new_process))
    #LOG_FILE_PATH = "./logs/kripke_audit_stream_3.log"
    LOG_FILE_PATH = log_file
    active_log_path = initialize_audit_logger(LOG_FILE_PATH)
    #provider = init_opentelemetry_logging()
    process_simulation(json.loads(new_process),active_log_path )
    #provider.shutdown()







