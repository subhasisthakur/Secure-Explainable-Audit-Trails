"""

get the traces as paramters updated bby unknown workflow 
consider leader follower game
follower wins by identifying what the leader wants to do

"""

from Data.process_data import generate_parameters,generate_sql_table_x 
import json
import sqlite3
import ollama

def clean_node(str_1):
    start = str_1.find("(")
    end = str_1.find(")")
    if start != -1 and end != -1:
        clean = str_1[:start] + str_1[end+1:]
    return clean


def generate_DB(node_df, edge_df,summary,db_name,data_id):

    #node_df, edge_df = get_process_data_for_zkp(data_id)
    #summary = generate_summary_x(node_df,edge_df)
    nodes = node_df['id']
    node_label = node_df['label']
    filtered_nodes = [item for item in nodes if item]
    filtered_node_labels_1 = [item for item in node_label if item]
    filtered_node_labels_2 = []

    for str_1 in filtered_node_labels_1:
        str_2 = str_1.replace("\n", ' ')
        filtered_node_labels_2.append(str_2)

    filtered_node_labels = []

    for item in filtered_node_labels_2:
        filtered_node_labels.append(clean_node(item).rstrip().replace("  ", " "))


    node_lists = list(edge_df['from_node']) + list(edge_df['to_node'])
    unique_node_names = list(set(node_lists))

    print('unique',len(unique_node_names))
    print('unique',unique_node_names)

    adjacency_matrix_1 = []

    n_1 = len(unique_node_names)
    adjacency_matrix_1 = [[0] * n_1 for _ in range(n_1)]

    for i in range(len(edge_df['from_node'])):
        v_1 = list(edge_df['from_node'])[i]
        v_2 = list(edge_df['to_node'])[i]
        id_1 = unique_node_names.index(v_1)
        id_2 = unique_node_names.index(v_2)
        print(v_1,v_2,id_1,id_2,'-----',len(edge_df['from_node']))
        print(v_1,id_1,'aaa')
        print(v_2,id_2,'bbb') 
        print(len(unique_node_names),'ccc')       
        adjacency_matrix_1[id_1][id_2] = 1

    try_again = True
    while try_again == True:
        param = generate_parameters(filtered_node_labels,adjacency_matrix_1,summary)
        param_json = json.loads(param)
        csv_param_names = [] 
        for item in param_json['all_parameters']:
            csv_param_names.append(item['name'])

        sql_table = generate_sql_table_x(summary,csv_param_names)

        matches  = sql_table.split('$')
        matches_1 = []
        for item in matches:
            if len(item) > 3:
                if '[' in item:
                    item.replace('[','')
                if ']' in item:
                    item.replace('[','')
                matches_1.append(item)
        status = []
        for item in matches_1: 
            print('table query',item)
            status.append(create_database(item,db_name))
        if 'failed' not in status:
            try_again = False
            print('try again DB')
        try_again = False



    return unique_node_names, adjacency_matrix_1


def create_database(sql_table,db_name):
    status_return = 'passed'
    try:
        conn = sqlite3.connect(db_name)
        cursor = conn.cursor()
        cursor.execute(sql_table)
        conn.commit()
        
    except Exception as e:
        print(f"Error creating table: {e}")
        status_return = 'failed'
    finally:
        conn.close()
    return status_return



def get_all_tables(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    query = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
    cursor.execute(query)
    tables = cursor.fetchall()
    #for table in tables:
    #    print(table[0])   
    conn.close()
    return tables


def generate_sqlite_overview(db_path: str) -> str:
    """Queries an SQLite database and returns a structured string schema overview."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Fetch all user-defined tables and views
    cursor.execute("""
        SELECT type, name 
        FROM sqlite_master 
        WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%'
        ORDER BY type DESC, name;
    """)
    schema_objects = cursor.fetchall()
    
    # Initialize the output string layout
    output = "=== DATABASE SCHEMA OVERVIEW ===\n"
    
    for obj_type, name in schema_objects:
        output += f"\n[{obj_type.upper()}] {name}\n"
        
        if obj_type == 'table':
            # Fetch structural columns
            cursor.execute(f"PRAGMA table_info('{name}');")
            columns = cursor.fetchall()
            output += "  Columns:\n"
            for col in columns:
                # col schema: (cid, name, type, notnull, dflt_value, pk)
                pk_marker = " [PRIMARY KEY]" if col[5] else ""
                null_marker = " NOT NULL" if col[3] else ""
                output += f"    - {col[1]} ({col[2]}){null_marker}{pk_marker}\n"
                
            # Fetch foreign key constraints
            cursor.execute(f"PRAGMA foreign_key_list('{name}');")
            fkeys = cursor.fetchall()
            if fkeys:
                output += "  Foreign Keys:\n"
                for fk in fkeys:
                    # fk schema: (id, seq, table, from, to, on_update, on_delete, match)
                    output += f"    - {fk[3]} -> {fk[2]}({fk[4]})\n"
                    
            # Fetch database indexes
            cursor.execute(f"PRAGMA index_list('{name}');")
            indices = cursor.fetchall()
            if indices:
                output += "  Indices:\n"
                for idx in indices:
                    # idx schema: (seq, name, unique, origin, partial)
                    uniq = "UNIQUE " if idx[2] else ""
                    output += f"    - {uniq}index: {idx[1]}\n"
                    
        elif obj_type == 'view':
            # Fetch underlying view generation SQL query
            cursor.execute(f"SELECT sql FROM sqlite_master WHERE type='view' AND name='{name}';")
            view_sql = cursor.fetchone()
            if view_sql and view_sql[0]:
                # Clean up spacing for readability
                clean_sql = " ".join(view_sql[0].split())
                output += f"  Definition: {clean_sql}\n"

    conn.close()
    return output



def generate_roles(db_description,nodes, edges):
    prompt = f"""          
          Consider the following process data represented as a graph. Nodes represent task or function and
          an edge represent flow between two tasks where task in the `from' node should be executed before
          task in `to' node. Outcome of task execution 
          at the `from' node will be passed to the task in the `to' node.  
          The data has two dataframes. In node_data there are four fields, (a) "id" (it means an unique id for the node), 
          (b)"label" (it means an description of the node), 
          (c)"task_type" (it means the task that the node executes), and (d)"original_name" 
          (means an alternate name of it or description of the task or function executed by the node).
          The edge_data contains three fields as (a)from_node, (b)to_node, and (c)label(may describe why these 
          two nodes are connected).  

          Further, consider the database schema given in db_description that an agent will use to execute the taskes mentioned 
          in the above process model.

          Based on these information, generate a description of the role that an agent will labelled with to execute this process that accesses the mentioned database.
        
          Combine all role descriptions into one single paragraph. Only output this single paragraph.
         
          db_description: \"{db_description}\"
          node_data: \"{nodes}\"
          edge_data: \"{edges}\"
          
    """
    response = ollama.generate(model="llama3.2", prompt=prompt, stream=False)
    generated_text = response['response']
    return generated_text

















