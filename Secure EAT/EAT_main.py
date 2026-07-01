from Data.process_data import get_process_data_for_zkp, generate_summary_x
from Data.generate_DB import generate_sqlite_overview, generate_DB
from Data.populate_simulated_DB import populate_simulated_DB
from Agent.agent_model import generate_log
from Agent.agent_functions import get_new_process_x,get_random_kripke_y
from Data.data_main import get_db
import string
import random
import json

data_id = 54

node_df, edge_df = get_process_data_for_zkp(data_id)

print(node_df)
print(edge_df)

summary = generate_summary_x(node_df,edge_df)

# onlyonce

db_name, filtered_node_labels, adjacency_matrix  = get_db(data_id,node_df,edge_df,summary)
db_schema = generate_sqlite_overview(db_name)
#filtered_node_labels,adjacency_matrix = set_data(node_df, edge_df)
new_process = get_random_kripke_y(summary,db_schema)
print(new_process)
LOG_FILE_PATH = "./logs/kripke_audit_stream_d.log"   
generate_log(new_process,LOG_FILE_PATH)

with open("./logs/process_model" + db_name + ".log", "a") as log_file:
    # indent=4 makes the JSON pretty-printed and easy to read
    json.dump(new_process, log_file, indent=4)
    log_file.write("\n") 












