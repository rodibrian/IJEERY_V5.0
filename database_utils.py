import psycopg2
import configparser
import os

# Function to load database configuration from config.ini
def load_db_config():
    config = configparser.ConfigParser()
    # Adjust this path if config.ini is not in the same directory as database_utils.py
    # For a project structure like:
    # my_app/
    # ├── app_main.py
    # ├── database_utils.py
    # └── config.ini
    # This path might need to be adjusted. A common pattern is to place config.ini at the root.
    # If config.ini is at the root of your 'ibosyApp' folder:
    # config_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'config.ini')
    # If config.ini is in the same directory as app_main.py (and database_utils is imported from there):
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(current_dir, '..')) # Assuming ibosyApp is the root
    config_file_path = os.path.join(project_root, 'config.ini')

    if not os.path.exists(config_file_path):
        print(f"ATTENTION: Le fichier de configuration '{config_file_path}' n'existe pas. Création avec les valeurs par défaut.")
        # Create a default config.ini if it doesn't exist
        config['database'] = {
            'dbname': 'dbijeery', # Default DB name
            'user': 'postgres',
            'password': 'root', # !! IMPORTANT: Change this to your actual default password
            'host': 'localhost',
            'port': '5432'
        }
        with open(config_file_path, 'w') as configfile:
            config.write(configfile)
        print("Fichier config.ini par défaut créé.")
        config.read(config_file_path) # Read it back to ensure it's loaded

    config.read(config_file_path)

    db_config = {}
    if 'database' in config:
        db_config['dbname'] = config['database'].get('dbname', 'efla_db')
        db_config['user'] = config['database'].get('user', 'postgres')
        db_config['password'] = config['database'].get('password', '') # Default empty password
        db_config['host'] = config['database'].get('host', 'localhost')
        db_config['port'] = config['database'].get('port', '5432')
    else:
        print("Section [database] non trouvée dans config.ini. Utilisation des valeurs par défaut.")
        db_config = {
            'dbname': 'dbijeery',
            'user': 'postgres',
            'password': 'root',
            'host': 'localhost',
            'port': '5432'
        }
    return db_config

# Function to save database configuration to config.ini
def save_db_config(new_config):
    config = configparser.ConfigParser()
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(current_dir, '..'))
    config_file_path = os.path.join(project_root, 'config.ini')

    # Read existing config to preserve other sections if any
    config.read(config_file_path)

    if 'database' not in config:
        config['database'] = {}

    config['database']['dbname'] = new_config.get('dbname', '')
    config['database']['user'] = new_config.get('user', '')
    config['database']['password'] = new_config.get('password', '')
    config['database']['host'] = new_config.get('host', '')
    config['database']['port'] = new_config.get('port', '')

    with open(config_file_path, 'w') as configfile:
        config.write(configfile)
    print(f"Configuration de la base de données sauvegardée dans {config_file_path}")

# Function to establish database connection
def get_db_connection():
    try:
        # Assurez-vous que la configuration est bien lue
        db_config = load_db_config() # Assurez-vous que cette fonction charge le bon fichier config

        conn = psycopg2.connect(
            host=db_config['host'],
            user=db_config['user'],
            password=db_config['password'],
            database=db_config['database'],
            port=db_config['port'],
            # Ajoutez cette ligne pour forcer l'encodage de la connexion
            client_encoding='latin1' 
        )
        return conn
    except Exception as e:
        print(f"Erreur de connexion à la base de données : {e}")
        return None

# Your existing get_annee_scolaire function, now using the new connection utility
def get_annee_scolaire():
    conn = None
    try:
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT designation FROM tb_anneescolaire WHERE est_actuel = FALSE;")
            result = cursor.fetchone()
            cursor.close()
            if result:
                return result[0]
            else:
                return "Année Scolaire Non Définie"
        else:
            return "Année Scolaire (DB non connectée)"
    except Exception as e:
        print(f"Erreur lors de la récupération de l'année scolaire: {e}")
        return "Erreur Année Scolaire"
    finally:
        if conn:
            conn.close()