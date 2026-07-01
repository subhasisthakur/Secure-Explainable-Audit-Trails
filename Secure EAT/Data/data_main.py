from Data.generate_DB import generate_DB
from Data.populate_simulated_DB import populate_simulated_DB
import random
import string


def generate_random_string(length):
    characters = string.ascii_letters + string.digits
    return ''.join(random.choices(characters, k=length))



def get_db(data_id,node_df,edge_df,summary):
    db_name = generate_random_string(10)
    node_name, adjacency_matrix  = generate_DB(node_df, edge_df,summary,db_name,data_id)
    populate_simulated_DB(db_name)
    print(db_name)
    return(db_name,node_name, adjacency_matrix)


