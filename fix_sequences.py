# -*- coding: utf-8 -*-
"""
Utilitaire pour corriger les séquences PostgreSQL après import manuel de données
Cela réinitialise les séquences SERIAL au bon ID
"""

import psycopg2
from config_loader import get_db_connection_params

def fix_sequences():
    """Réinitialise toutes les séquences SERIAL après import manuel"""
    
    db_params = get_db_connection_params()
    
    try:
        conn = psycopg2.connect(**db_params)
        cursor = conn.cursor()
        
        # Liste des tables avec colonne SERIAL à corriger
        tables_to_fix = [
            ('tb_categoriearticle', 'idca'),
            ('tb_categoriecompte', 'idcc'),
            ('tb_client', 'idClient'),
            ('tb_fournisseur', 'idfrs'),
            ('tb_article', 'idarticle'),
            ('tb_personnel', 'idpersonnel'),
            ('tb_fonction', 'idfonction'),
            ('tb_typeclient', 'idtypeclient'),
            ('tb_typepmt', 'idtypepmt'),
            ('tb_unite', 'idunite'),
            ('tb_magasin', 'idmagasin'),
            ('tb_banque', 'idbanque'),
            ('tb_caisse', 'idcaisse'),
        ]
        
        print("🔧 Correction des séquences PostgreSQL...")
        
        for table_name, column_name in tables_to_fix:
            try:
                # Récupère le maximum ID
                cursor.execute(f"SELECT MAX({column_name}) FROM {table_name}")
                max_id = cursor.fetchone()[0]
                
                if max_id is None:
                    max_id = 0
                
                # Récupère le nom de la séquence
                cursor.execute(f"""
                    SELECT pg_get_serial_sequence('{table_name}', '{column_name}')
                """)
                sequence_name = cursor.fetchone()[0]
                
                if sequence_name:
                    # Réinitialise la séquence au prochain ID
                    next_id = max_id + 1
                    cursor.execute(f"ALTER SEQUENCE {sequence_name} RESTART WITH {next_id}")
                    print(f"✅ {table_name}.{column_name}: Séquence réinitialisée à {next_id}")
                else:
                    print(f"⚠️  {table_name}.{column_name}: Pas de séquence trouvée")
                    
            except psycopg2.Error as e:
                print(f"❌ {table_name}.{column_name}: Erreur - {e}")
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print("\n✨ Correction des séquences terminée!")
        
    except psycopg2.Error as e:
        print(f"❌ Erreur de connexion: {e}")

if __name__ == "__main__":
    fix_sequences()
