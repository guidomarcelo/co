import os
import sqlite3
from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload

# Asegurar que existe el directorio de uploads
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Configuración de base de datos
DB_NAME = 'inmuebles.db'

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    
    # Tabla de inmuebles
    c.execute('''
        CREATE TABLE IF NOT EXISTS properties (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            address TEXT NOT NULL,
            city TEXT NOT NULL,
            size REAL,
            rooms INTEGER,
            description TEXT,
            createdAt TEXT,
            updatedAt TEXT
        )
    ''')
    
    # Tabla de documentos
    c.execute('''
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            propertyId TEXT NOT NULL,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            date TEXT NOT NULL,
            notes TEXT,
            fileName TEXT,
            fileType TEXT,
            fileSize INTEGER,
            createdAt TEXT,
            updatedAt TEXT,
            FOREIGN KEY (propertyId) REFERENCES properties (id) ON DELETE CASCADE
        )
    ''')
    
    conn.commit()
    conn.close()

# Inicializar DB al arrancar
init_db()

# --- Rutas API ---

# Servir el frontend
@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

# Servir archivos subidos
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# PROPERTIES
@app.route('/api/properties', methods=['GET'])
def get_properties():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM properties')
    rows = c.fetchall()
    properties = [dict(row) for row in rows]
    conn.close()
    return jsonify(properties)

@app.route('/api/properties', methods=['POST'])
def create_property():
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        INSERT INTO properties (id, name, type, address, city, size, rooms, description, createdAt, updatedAt)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        data['id'], data['name'], data['type'], data['address'], data['city'],
        data.get('size'), data.get('rooms'), data.get('description'),
        data['createdAt'], data['updatedAt']
    ))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Inmueble creado', 'data': data}), 201

@app.route('/api/properties/<id>', methods=['PUT'])
def update_property(id):
    data = request.json
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        UPDATE properties 
        SET name=?, type=?, address=?, city=?, size=?, rooms=?, description=?, updatedAt=?
        WHERE id=?
    ''', (
        data['name'], data['type'], data['address'], data['city'],
        data.get('size'), data.get('rooms'), data.get('description'),
        data['updatedAt'], id
    ))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Inmueble actualizado', 'data': data})

@app.route('/api/properties/<id>', methods=['DELETE'])
def delete_property(id):
    conn = get_db()
    c = conn.cursor()
    # Primero borrar archivos físicos asociados
    c.execute('SELECT fileName FROM documents WHERE propertyId = ?', (id,))
    files = c.fetchall()
    for f in files:
        if f['fileName']:
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], f['fileName'])
            if os.path.exists(file_path):
                os.remove(file_path)
    
    # Borrar de DB (ON DELETE CASCADE debería manejar los documentos en DB, pero lo haremos explícito si sqlite no tiene FK activado por defecto)
    c.execute('DELETE FROM documents WHERE propertyId = ?', (id,))
    c.execute('DELETE FROM properties WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Inmueble eliminado'})

# DOCUMENTS
@app.route('/api/documents', methods=['GET'])
def get_documents():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM documents')
    rows = c.fetchall()
    documents = [dict(row) for row in rows]
    conn.close()
    return jsonify(documents)

@app.route('/api/documents', methods=['POST'])
def create_document():
    # Manejar multipart/form-data
    if 'data' not in request.form:
        return jsonify({'error': 'No data provided'}), 400
    
    import json
    document_data = json.loads(request.form['data'])
    
    file_name = None
    file_type = None
    file_size = 0
    
    # Manejar archivo subido
    if 'file' in request.files:
        file = request.files['file']
        if file and file.filename:
            original_filename = secure_filename(file.filename)
            # Generar nombre único para evitar colisiones
            file_ext = os.path.splitext(original_filename)[1]
            unique_filename = f"{document_data['id']}_{int(datetime.datetime.now().timestamp())}{file_ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
            
            file_name = unique_filename
            file_type = file.content_type
            # Obtener tamaño real guardado
            file_size = os.path.getsize(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
    
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        INSERT INTO documents (id, propertyId, name, type, date, notes, fileName, fileType, fileSize, createdAt, updatedAt)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        document_data['id'], document_data['propertyId'], document_data['name'],
        document_data['type'], document_data['date'], document_data.get('notes'),
        file_name, file_type, file_size,
        document_data['createdAt'], document_data['updatedAt']
    ))
    conn.commit()
    conn.close()
    
    # Devolver el objeto actualizado con los datos del archivo
    document_data['fileName'] = file_name
    document_data['fileType'] = file_type
    document_data['fileSize'] = file_size
    
    return jsonify({'message': 'Documento creado', 'data': document_data}), 201

@app.route('/api/documents/<id>', methods=['PUT'])
def update_document(id):
    if 'data' not in request.form:
        return jsonify({'error': 'No data provided'}), 400
        
    import json
    document_data = json.loads(request.form['data'])
    
    conn = get_db()
    c = conn.cursor()
    
    # Verificar si hay archivo nuevo
    if 'file' in request.files:
        file = request.files['file']
        if file and file.filename:
            # Borrar archivo anterior si existe
            c.execute('SELECT fileName FROM documents WHERE id = ?', (id,))
            row = c.fetchone()
            if row and row['fileName']:
                old_path = os.path.join(app.config['UPLOAD_FOLDER'], row['fileName'])
                if os.path.exists(old_path):
                    os.remove(old_path)
            
            # Guardar nuevo
            original_filename = secure_filename(file.filename)
            file_ext = os.path.splitext(original_filename)[1]
            unique_filename = f"{id}_{int(datetime.datetime.now().timestamp())}{file_ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
            
            document_data['fileName'] = unique_filename
            document_data['fileType'] = file.content_type
            document_data['fileSize'] = os.path.getsize(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
            
            c.execute('''
                UPDATE documents 
                SET fileName=?, fileType=?, fileSize=?
                WHERE id=?
            ''', (document_data['fileName'], document_data['fileType'], document_data['fileSize'], id))
    
    # Actualizar datos de texto
    c.execute('''
        UPDATE documents 
        SET name=?, type=?, date=?, notes=?, updatedAt=?
        WHERE id=?
    ''', (
        document_data['name'], document_data['type'], document_data['date'],
        document_data.get('notes'), document_data['updatedAt'], id
    ))
    
    conn.commit()
    conn.close()
    return jsonify({'message': 'Documento actualizado', 'data': document_data})

@app.route('/api/documents/<id>', methods=['DELETE'])
def delete_document(id):
    conn = get_db()
    c = conn.cursor()
    
    # Obtener nombre de archivo para borrarlo
    c.execute('SELECT fileName FROM documents WHERE id = ?', (id,))
    row = c.fetchone()
    if row and row['fileName']:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], row['fileName'])
        if os.path.exists(file_path):
            os.remove(file_path)
            
    c.execute('DELETE FROM documents WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Documento eliminado'})

if __name__ == '__main__':
    # host='0.0.0.0' permite acceso desde la red local
    app.run(host='0.0.0.0', port=5000, debug=True)
