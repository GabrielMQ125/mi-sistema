from flask import Flask, render_template, request, redirect, session, jsonify, send_file
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from datetime import datetime
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
import traceback
import io
import os
import json

app = Flask(__name__)

# Configuración de secret key - Usar variable de entorno en producción
app.secret_key = os.environ.get('SECRET_KEY', 'clave_secreta_para_desarrollo_123456')

# 🔗 CONFIGURACIÓN GOOGLE SHEETS
scope = ["https://spreadsheets.google.com/feeds",
         "https://www.googleapis.com/auth/drive"]

# Detectar si estamos en producción (Render)
IN_PRODUCTION = os.environ.get('RENDER', False)

try:
    if IN_PRODUCTION:
        # En Render, las credenciales vienen como variable de entorno
        creds_json = os.environ.get('GOOGLE_CREDENTIALS')
        if creds_json:
            creds_dict = json.loads(creds_json)
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
        else:
            raise Exception("No se encontraron credenciales de Google")
    else:
        # En desarrollo local
        creds = ServiceAccountCredentials.from_json_keyfile_name("credenciales.json", scope)
    
    client = gspread.authorize(creds)
    spreadsheet = client.open("Respuestas Formulario")
    
    prof_sheet = spreadsheet.worksheet("PROFESORES")
    est_sheet = spreadsheet.worksheet("ESTUDIANTES")
    resp_sheet = spreadsheet.worksheet("RESPUESTAS")
    mat_sheet = spreadsheet.worksheet("MATERIAS")
    
    print("✅ Conexión exitosa con Google Sheets")
    
except Exception as e:
    print(f"❌ Error de conexión: {e}")
    if not IN_PRODUCTION:
        raise e

# ==================== FUNCIONES AUXILIARES ====================

def convertir_a_booleano(valor):
    """Convierte cualquier valor a booleano"""
    if valor is None:
        return False
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, str):
        valor_limpio = valor.strip().upper()
        return valor_limpio == "TRUE" or valor_limpio == "VERDADERO" or valor_limpio == "1"
    if isinstance(valor, (int, float)):
        return valor == 1
    return False

def booleano_a_texto(valor):
    """Convierte booleano a texto"""
    return "TRUE" if valor else "FALSE"

def generar_reporte_pdf(profesor, cursos_data, materias_data):
    """Genera reporte PDF"""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter),
                           rightMargin=30, leftMargin=30,
                           topMargin=30, bottomMargin=30)
    
    styles = getSampleStyleSheet()
    titulo_style = ParagraphStyle(
        'TituloStyle',
        parent=styles['Heading1'],
        fontSize=16,
        alignment=1,
        spaceAfter=20,
        textColor=colors.HexColor('#4a6cf7')
    )
    
    subtitulo_style = ParagraphStyle(
        'SubtituloStyle',
        parent=styles['Heading2'],
        fontSize=12,
        alignment=1,
        spaceAfter=10,
        textColor=colors.HexColor('#666666')
    )
    
    curso_style = ParagraphStyle(
        'CursoStyle',
        parent=styles['Heading3'],
        fontSize=14,
        spaceAfter=10,
        spaceBefore=15,
        textColor=colors.HexColor('#333333')
    )
    
    elementos = []
    
    fecha_actual = datetime.now().strftime("%d/%m/%Y %H:%M")
    titulo = Paragraph(f"<b>REPORTE DE EVALUACIONES</b>", titulo_style)
    elementos.append(titulo)
    
    subtitulo = Paragraph(f"Profesor: {profesor}<br/>Fecha: {fecha_actual}", subtitulo_style)
    elementos.append(subtitulo)
    elementos.append(Spacer(1, 20))
    
    for curso_nombre, alumnos in cursos_data.items():
        elementos.append(Paragraph(f"<b>Curso: {curso_nombre}</b>", curso_style))
        elementos.append(Spacer(1, 10))
        
        materias_lista = [materias_data[mid] for mid in sorted(materias_data.keys())]
        encabezados = ["Alumno"] + materias_lista
        tabla_datos = [encabezados]
        
        total_materias_marcadas = 0
        total_posibles = 0
        
        for alumno in alumnos:
            fila = [alumno]
            for materia_id in sorted(materias_data.keys()):
                key = f"{curso_nombre}_{alumno}_{materia_id}"
                estado = session.get(f"estado_temp_{key}", False)
                
                if estado:
                    fila.append("✓")
                    total_materias_marcadas += 1
                else:
                    fila.append("")
                total_posibles += 1
            
            tabla_datos.append(fila)
        
        tabla = Table(tabla_datos, repeatRows=1)
        
        tabla.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4a6cf7')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        
        elementos.append(tabla)
        
        if total_posibles > 0:
            porcentaje = (total_materias_marcadas / total_posibles) * 100
            estadisticas = Paragraph(
                f"<i>Estadísticas: {total_materias_marcadas} evaluaciones de {total_posibles} posibles ({porcentaje:.1f}%)</i>",
                styles['Italic']
            )
            elementos.append(Spacer(1, 5))
            elementos.append(estadisticas)
        
        elementos.append(Spacer(1, 20))
    
    elementos.append(Spacer(1, 30))
    
    total_general_marcadas = 0
    total_general_posibles = 0
    
    for curso_nombre, alumnos in cursos_data.items():
        for alumno in alumnos:
            for materia_id in sorted(materias_data.keys()):
                key = f"{curso_nombre}_{alumno}_{materia_id}"
                if session.get(f"estado_temp_{key}", False):
                    total_general_marcadas += 1
                total_general_posibles += 1
    
    if total_general_posibles > 0:
        porcentaje_general = (total_general_marcadas / total_general_posibles) * 100
        
        resumen_style = ParagraphStyle(
            'ResumenStyle',
            parent=styles['Normal'],
            fontSize=10,
            alignment=1,
            textColor=colors.HexColor('#666666')
        )
        
        resumen_texto = f"""
        <b>RESUMEN GENERAL</b><br/>
        Total evaluaciones realizadas: {total_general_marcadas}<br/>
        Total evaluaciones posibles: {total_general_posibles}<br/>
        Porcentaje de avance: {porcentaje_general:.1f}%<br/>
        Generado: {fecha_actual}
        """
        
        resumen = Paragraph(resumen_texto, resumen_style)
        elementos.append(resumen)
    
    doc.build(elementos)
    buffer.seek(0)
    
    return buffer

# ==================== RUTAS ====================

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        usuario = request.form.get('usuario', '').strip().upper()
        
        if not usuario:
            return "Por favor ingrese un usuario"
        
        try:
            profesores = prof_sheet.get_all_records()
            
            for p in profesores:
                if p.get('usuario', '').upper() == usuario:
                    materias = []
                    for campo in ['m1', 'm2', 'm3']:
                        if p.get(campo):
                            try:
                                materias.append(int(p[campo]))
                            except:
                                pass
                    
                    cursos_str = str(p.get('cursos', ''))
                    cursos = [x.strip() for x in cursos_str.split(",") if x.strip()]
                    
                    session['usuario'] = usuario
                    session['materias'] = materias
                    session['cursos'] = cursos
                    
                    return redirect('/panel')
            
            return f"❌ Usuario '{usuario}' no encontrado"
        
        except Exception as e:
            return f"Error al verificar usuario: {e}"
    
    return render_template('login.html')

@app.route('/panel')
def panel():
    if 'usuario' not in session:
        return redirect('/')
    
    try:
        estudiantes = est_sheet.get_all_records()
        cursos = {}
        
        for est in estudiantes:
            curso = str(est.get('curso', ''))
            nombre = est.get('nombre', '')
            if curso in session['cursos'] and nombre:
                if curso not in cursos:
                    cursos[curso] = []
                if nombre not in cursos[curso]:
                    cursos[curso].append(nombre)
        
        materias_data = mat_sheet.get_all_records()
        materias = {}
        for m in materias_data:
            try:
                materias[int(m['id'])] = m['nombre']
            except:
                pass
        
        todas_respuestas = resp_sheet.get_all_records()
        estado = {}
        
        for respuesta in todas_respuestas:
            if respuesta.get('profesor', '').upper() == session['usuario'].upper():
                curso = respuesta.get('curso', '')
                alumno = respuesta.get('alumno', '')
                
                for i in range(1, 16):
                    key = f"{curso}_{alumno}_{i}"
                    columna = f"m{i}"
                    valor = respuesta.get(columna, False)
                    estado[key] = convertir_a_booleano(valor)
        
        for key, value in estado.items():
            session[f"estado_temp_{key}"] = value
        
        return render_template('panel.html',
                               cursos=cursos,
                               materias=materias,
                               materias_user=session['materias'],
                               estado=estado,
                               usuario=session['usuario'])
    
    except Exception as e:
        return f"Error al cargar el panel: {e}"

@app.route('/guardar', methods=['POST'])
def guardar():
    try:
        data = request.json
        
        profesor = session.get('usuario', '').upper()
        curso = data.get('curso')
        alumno = data.get('alumno')
        materia = int(data.get('materia'))
        valor = data.get('valor')
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        valor_texto = booleano_a_texto(valor)
        
        key = f"{curso}_{alumno}_{materia}"
        session[f"estado_temp_{key}"] = valor
        
        todas_filas = resp_sheet.get_all_values()
        
        num_fila = None
        for idx, fila in enumerate(todas_filas, start=1):
            if idx == 1:
                continue
            if len(fila) >= 3:
                if (fila[0].upper() == profesor and 
                    fila[1] == curso and 
                    fila[2] == alumno):
                    num_fila = idx
                    break
        
        columna_materia = 3 + materia
        
        if num_fila:
            resp_sheet.update_cell(num_fila, columna_materia, valor_texto)
            resp_sheet.update_cell(num_fila, 19, fecha)
        else:
            nueva_fila = [profesor, curso, alumno]
            for _ in range(15):
                nueva_fila.append("FALSE")
            nueva_fila.append(fecha)
            
            resp_sheet.append_row(nueva_fila)
            
            todas_filas_nuevas = resp_sheet.get_all_values()
            for idx, fila in enumerate(todas_filas_nuevas, start=1):
                if idx == 1:
                    continue
                if len(fila) >= 3:
                    if (fila[0].upper() == profesor and 
                        fila[1] == curso and 
                        fila[2] == alumno):
                        resp_sheet.update_cell(idx, columna_materia, valor_texto)
                        break
        
        return jsonify({
            "success": True,
            "mensaje": "Guardado correctamente"
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route('/pdf')
def pdf():
    if 'usuario' not in session:
        return redirect('/')
    
    try:
        profesor = session['usuario']
        
        estudiantes = est_sheet.get_all_records()
        cursos = {}
        
        for est in estudiantes:
            curso = str(est.get('curso', ''))
            nombre = est.get('nombre', '')
            if curso in session['cursos'] and nombre:
                if curso not in cursos:
                    cursos[curso] = []
                if nombre not in cursos[curso]:
                    cursos[curso].append(nombre)
        
        materias_data = mat_sheet.get_all_records()
        materias = {}
        for m in materias_data:
            try:
                materias[int(m['id'])] = m['nombre']
            except:
                pass
        
        materias_profesor = {mid: materias[mid] for mid in session['materias'] if mid in materias}
        
        pdf_buffer = generar_reporte_pdf(profesor, cursos, materias_profesor)
        
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=f"reporte_{profesor}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
            mimetype='application/pdf'
        )
    
    except Exception as e:
        return f"Error al generar PDF: {e}"

@app.route('/logout')
def logout():
    keys_to_remove = [key for key in session.keys() if key.startswith('estado_temp_')]
    for key in keys_to_remove:
        session.pop(key, None)
    
    session.clear()
    return redirect('/')

@app.route('/diagnostico')
def diagnostico():
    if 'usuario' not in session:
        return redirect('/')
    
    try:
        todas_filas = resp_sheet.get_all_values()
        
        resultado = {
            "usuario": session['usuario'],
            "encabezados": todas_filas[0] if todas_filas else [],
            "mis_registros": []
        }
        
        for i, fila in enumerate(todas_filas[1:], start=2):
            if len(fila) > 0 and fila[0].upper() == session['usuario'].upper():
                registro = {
                    "fila_numero": i,
                    "profesor": fila[0] if len(fila) > 0 else "",
                    "curso": fila[1] if len(fila) > 1 else "",
                    "alumno": fila[2] if len(fila) > 2 else "",
                }
                for m in range(1, 16):
                    col_idx = 3 + m - 1
                    registro[f"m{m}"] = fila[col_idx] if len(fila) > col_idx else ""
                registro["fecha"] = fila[18] if len(fila) > 18 else ""
                resultado["mis_registros"].append(registro)
        
        return jsonify(resultado)
    
    except Exception as e:
        return jsonify({"error": str(e)})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)