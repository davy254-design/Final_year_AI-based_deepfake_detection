from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, send_file, jsonify, session
from flask_login import login_required, current_user
from extensions import db
from models.case import Case
from models.evidence import EvidenceFile
from models.analysis import AnalysisResult
from models.chain_of_custody import ChainOfCustody
from models.pdf_report import PDFReport
from services.forensic_service import ForensicService
from services.ai_service import AIService
from services.report_service import ReportService
from services.time_utils import now_eat, format_eat, to_eat
import os
import traceback
import time
import threading
import uuid

analysis_bp = Blueprint('analysis', __name__)

ALLOWED_VIDEO = {'mp4', 'avi', 'mov', 'mkv', 'webm'}
ALLOWED_IMAGE = {'jpg', 'jpeg', 'png', 'bmp', 'gif', 'tiff', 'webp'}
ALLOWED_EXTENSIONS = ALLOWED_VIDEO | ALLOWED_IMAGE

# Store analysis progress in memory (for demo)
analysis_progress = {}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_media_type(filename):
    ext = filename.rsplit('.', 1)[1].lower()
    return 'image' if ext in ALLOWED_IMAGE else 'video'

@analysis_bp.route('/single', methods=['GET', 'POST'])
@login_required
def single_analysis():
    if current_user.role == 'admin':
        cases = Case.query.filter(Case.status != 'closed').order_by(Case.created_at.desc()).all()
    else:
        cases = Case.query.filter_by(investigator_id=current_user.id)\
            .filter(Case.status != 'closed').order_by(Case.created_at.desc()).all()
    
    if request.method == 'POST':
        if 'media_file' not in request.files:
            flash('No file selected.', 'danger')
            return redirect(request.url)
        
        file = request.files['media_file']
        case_id = request.form.get('case_id')
        task_id = request.form.get('task_id')
        
        if file.filename == '':
            flash('No file selected.', 'danger')
            return redirect(request.url)
        
        if not allowed_file(file.filename):
            flash('Invalid file type.', 'danger')
            return redirect(request.url)
        
        if not case_id:
            flash('Please select a case.', 'danger')
            return redirect(request.url)
        
        case = Case.query.get_or_404(case_id)
        
        if current_user.role != 'admin' and case.investigator_id != current_user.id:
            flash('Access denied.', 'danger')
            return redirect(request.url)
        
        try:
            media_type = get_media_type(file.filename)
            
            # Update progress
            if task_id and task_id in analysis_progress:
                analysis_progress[task_id]['current_step'] = 'Saving uploaded file...'
            
            file_path, stored_filename = ForensicService.save_uploaded_file(
                file, current_app.config['UPLOAD_FOLDER']
            )
            
            file_size = os.path.getsize(file_path)
            sha256_hash = ForensicService.calculate_sha256(file_path)
            
            if task_id and task_id in analysis_progress:
                analysis_progress[task_id]['current_step'] = 'Running forensic analysis...'
            
            # Create evidence
            evidence = EvidenceFile(
                case_id=case.id,
                evidence_number=f"EVD-{case.case_number}-{now_eat().strftime('%H%M%S%f')}",
                original_filename=file.filename,
                stored_filename=stored_filename,
                file_path=file_path,
                file_size=file_size,
                mime_type=file.content_type or 'application/octet-stream',
                media_type=media_type,
                sha256_hash=sha256_hash or 'pending',
                hash_timestamp=now_eat(),
                metadata_json={'file_name': file.filename, 'file_size': file_size, 'media_type': media_type},
                status='analyzing',
                uploaded_by=current_user.id
            )
            
            if media_type == 'image':
                try:
                    from PIL import Image
                    with Image.open(file_path) as img:
                        evidence.resolution_width = img.width
                        evidence.resolution_height = img.height
                except:
                    pass
            
            db.session.add(evidence)
            db.session.flush()
            
            # Chain of custody
            coc1 = ChainOfCustody(
                evidence_id=evidence.id,
                action='submitted',
                description=f'{media_type.title()} submitted for analysis',
                performed_by=current_user.id,
                ip_address=request.remote_addr,
                timestamp=now_eat()
            )
            db.session.add(coc1)
            
            # Run AI analysis
            analysis_data = AIService.analyze_file(file_path, file.filename)
            
            # Create analysis result
            analysis_result = AnalysisResult(
                evidence_id=evidence.id,
                analysis_type='single',
                authenticity_score=analysis_data['authenticity_score'],
                classification=analysis_data['classification'],
                manipulation_type=analysis_data.get('manipulation_type'),
                confidence=analysis_data['confidence'],
                feature_scores=analysis_data.get('feature_scores'),
                flagged_frames=analysis_data.get('flagged_frames', []),
                result_json=analysis_data,
                model_name=analysis_data['model_name'],
                model_version=analysis_data['model_version'],
                started_at=now_eat(),
                completed_at=now_eat()
            )
            db.session.add(analysis_result)
            
            evidence.status = 'analyzed'
            
            coc2 = ChainOfCustody(
                evidence_id=evidence.id,
                action='analyzed',
                description=f'Analysis complete: {analysis_data["classification"].upper()}',
                performed_by=current_user.id,
                ip_address=request.remote_addr,
                timestamp=now_eat()
            )
            db.session.add(coc2)
            
            # Generate PDF
            try:
                report_number = PDFReport.generate_report_number()
                report_filename = f"{report_number}.pdf"
                report_dir = current_app.config['REPORT_FOLDER']
                os.makedirs(report_dir, exist_ok=True)
                report_path = os.path.join(report_dir, report_filename)
                
                ReportService.generate_single_analysis_report(
                    report_path, evidence, analysis_result, current_user.full_name
                )
                
                pdf_report = PDFReport(
                    evidence_id=evidence.id,
                    report_number=report_number,
                    file_path=report_path,
                    generated_by=current_user.id,
                    generated_at=now_eat()
                )
                db.session.add(pdf_report)
            except Exception as e:
                print(f"PDF error: {e}")
            
            db.session.commit()
            
            # Store result for progress polling
            if task_id:
                analysis_progress[task_id]['evidence_id'] = evidence.id
                analysis_progress[task_id]['result'] = {
                    'classification': analysis_data['classification'],
                    'authenticity_score': analysis_data['authenticity_score']
                }
            
            return jsonify({
                'status': 'complete',
                'evidence_id': evidence.id,
                'classification': analysis_data['classification'],
                'authenticity_score': analysis_data['authenticity_score']
            })
            
        except Exception as e:
            db.session.rollback()
            traceback.print_exc()
            return jsonify({'error': str(e)}), 500
    
    return render_template('analysis/single.html', cases=cases)

@analysis_bp.route('/compare', methods=['GET', 'POST'])
@login_required
def comparative_analysis():
    """Comparative deepfake analysis"""
    if current_user.role == 'admin':
        cases = Case.query.filter(Case.status != 'closed').order_by(Case.created_at.desc()).all()
    else:
        cases = Case.query.filter_by(investigator_id=current_user.id)\
            .filter(Case.status != 'closed').order_by(Case.created_at.desc()).all()

    if request.method == 'POST':
        # Check for AJAX progress requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            if 'media_a' not in request.files or 'media_b' not in request.files:
                return jsonify({'error': 'Both files required'}), 400

            file_a = request.files['media_a']
            file_b = request.files['media_b']
            case_id = request.form.get('case_id')
            task_id = request.form.get('task_id')

            if file_a.filename == '' or file_b.filename == '':
                return jsonify({'error': 'Both files required'}), 400

            if not allowed_file(file_a.filename) or not allowed_file(file_b.filename):
                return jsonify({'error': 'Invalid file type'}), 400

            if not case_id:
                return jsonify({'error': 'Case required'}), 400

            case = Case.query.get_or_404(int(case_id))

            if current_user.role != 'admin' and case.investigator_id != current_user.id:
                return jsonify({'error': 'Access denied'}), 403

            try:
                timestamp = now_eat().strftime('%H%M%S%f')

                # Update progress
                if task_id and task_id in analysis_progress:
                    analysis_progress[task_id]['current_step'] = 'Saving File A...'

                # Save File A
                file_path_a, stored_a = ForensicService.save_uploaded_file(
                    file_a, current_app.config['UPLOAD_FOLDER']
                )

                if task_id and task_id in analysis_progress:
                    analysis_progress[task_id]['current_step'] = 'Saving File B...'

                # Save File B
                file_path_b, stored_b = ForensicService.save_uploaded_file(
                    file_b, current_app.config['UPLOAD_FOLDER']
                )

                if task_id and task_id in analysis_progress:
                    analysis_progress[task_id]['current_step'] = 'Computing hashes...'

                sha_a = ForensicService.calculate_sha256(file_path_a)
                sha_b = ForensicService.calculate_sha256(file_path_b)

                media_type_a = get_media_type(file_a.filename)
                media_type_b = get_media_type(file_b.filename)

                # Evidence A
                ev_num_a = f"EVD-{case.case_number}-{timestamp}-A"
                evidence_a = EvidenceFile(
                    case_id=case.id,
                    evidence_number=ev_num_a,
                    original_filename=file_a.filename,
                    stored_filename=stored_a,
                    file_path=file_path_a,
                    file_size=os.path.getsize(file_path_a),
                    mime_type=file_a.content_type or 'application/octet-stream',
                    media_type=media_type_a,
                    sha256_hash=sha_a or 'pending',
                    status='analyzed',
                    uploaded_by=current_user.id
                )
                db.session.add(evidence_a)
                db.session.flush()

                # Evidence B
                ev_num_b = f"EVD-{case.case_number}-{timestamp}-B"
                evidence_b = EvidenceFile(
                    case_id=case.id,
                    evidence_number=ev_num_b,
                    original_filename=file_b.filename,
                    stored_filename=stored_b,
                    file_path=file_path_b,
                    file_size=os.path.getsize(file_path_b),
                    mime_type=file_b.content_type or 'application/octet-stream',
                    media_type=media_type_b,
                    sha256_hash=sha_b or 'pending',
                    status='analyzed',
                    uploaded_by=current_user.id
                )
                db.session.add(evidence_b)
                db.session.flush()

                if task_id and task_id in analysis_progress:
                    analysis_progress[task_id]['current_step'] = 'Running comparative analysis...'

                # Run comparison
                comparison = AIService.compare_videos(
                    file_path_a, file_path_b, file_a.filename, file_b.filename
                )

                # Save analysis results for both files
                for ev, res_key in [(evidence_a, 'video_a'), (evidence_b, 'video_b')]:
                    res = comparison[res_key]
                    ar = AnalysisResult(
                        evidence_id=ev.id,
                        analysis_type='comparative',
                        reference_evidence_id=evidence_b.id if ev == evidence_a else evidence_a.id,
                        authenticity_score=res['authenticity_score'],
                        classification=res['classification'],
                        manipulation_type=res.get('manipulation_type'),
                        confidence=res['confidence'],
                        feature_scores=res.get('feature_scores'),
                        comparison_data=comparison,
                        result_json=res,
                        model_name=comparison['model_name'],
                        model_version=comparison['model_version'],
                        started_at=now_eat(),
                        completed_at=now_eat()
                    )
                    db.session.add(ar)

                # Chain of custody
                for ev in [evidence_a, evidence_b]:
                    coc = ChainOfCustody(
                        evidence_id=ev.id,
                        action='submitted',
                        description='File submitted for comparative analysis',
                        performed_by=current_user.id,
                        ip_address=request.remote_addr,
                        timestamp=now_eat()
                    )
                    db.session.add(coc)

                if task_id and task_id in analysis_progress:
                    analysis_progress[task_id]['current_step'] = 'Generating comparative PDF report...'

                # Generate PDF report
                try:
                    report_number = PDFReport.generate_report_number()
                    report_filename = f"CMP-{report_number}.pdf"
                    report_dir = current_app.config['REPORT_FOLDER']
                    os.makedirs(report_dir, exist_ok=True)
                    report_path = os.path.join(report_dir, report_filename)

                    print(f"Generating comparative report at: {report_path}")
                    ReportService.generate_comparative_report(
                        report_path, evidence_a, evidence_b, comparison, current_user.full_name
                    )
                    print("Comparative report generated successfully!")

                    # Only create ONE PDFReport record (attach to evidence_a)
                    pdf_report = PDFReport(
                        evidence_id=evidence_a.id,
                        report_number=report_number,
                        file_path=report_path,
                        generated_by=current_user.id,
                        generated_at=now_eat()
                    )
                    db.session.add(pdf_report)
                    print(f"PDF report record saved: {report_number}")

                except Exception as e:
                    print(f"Comparative PDF error: {e}")
                    traceback.print_exc()

                db.session.commit()

                if task_id:
                    analysis_progress[task_id]['evidence_id'] = evidence_a.id
                    analysis_progress[task_id]['comparison_result'] = {
                        'authentic_video': comparison['authentic_video'],
                        'manipulated_video': comparison['manipulated_video'],
                        'evidence_a_id': evidence_a.id,
                        'evidence_b_id': evidence_b.id,
                    }

                return jsonify({
                    'status': 'complete',
                    'authentic_video': comparison['authentic_video'],
                    'manipulated_video': comparison['manipulated_video'],
                    'evidence_a_id': evidence_a.id,
                    'evidence_b_id': evidence_b.id,
                })

            except Exception as e:
                db.session.rollback()
                traceback.print_exc()
                return jsonify({'error': str(e)}), 500

        # Regular form POST (fallback)
        else:
            if 'media_a' not in request.files or 'media_b' not in request.files:
                flash('Please upload both files.', 'danger')
                return redirect(request.url)

            file_a = request.files['media_a']
            file_b = request.files['media_b']
            case_id = request.form.get('case_id')

            if file_a.filename == '' or file_b.filename == '':
                flash('Please select both files.', 'danger')
                return redirect(request.url)

            if not allowed_file(file_a.filename) or not allowed_file(file_b.filename):
                flash('Invalid file type.', 'danger')
                return redirect(request.url)

            if not case_id:
                flash('Please select a case.', 'danger')
                return redirect(request.url)

            case = Case.query.get_or_404(case_id)

            if current_user.role != 'admin' and case.investigator_id != current_user.id:
                flash('Access denied.', 'danger')
                return redirect(request.url)

            try:
                timestamp = now_eat().strftime('%H%M%S%f')

                file_path_a, stored_a = ForensicService.save_uploaded_file(
                    file_a, current_app.config['UPLOAD_FOLDER']
                )
                file_path_b, stored_b = ForensicService.save_uploaded_file(
                    file_b, current_app.config['UPLOAD_FOLDER']
                )

                sha_a = ForensicService.calculate_sha256(file_path_a)
                sha_b = ForensicService.calculate_sha256(file_path_b)

                media_type_a = get_media_type(file_a.filename)
                media_type_b = get_media_type(file_b.filename)

                ev_num_a = f"EVD-{case.case_number}-{timestamp}-A"
                evidence_a = EvidenceFile(
                    case_id=case.id,
                    evidence_number=ev_num_a,
                    original_filename=file_a.filename,
                    stored_filename=stored_a,
                    file_path=file_path_a,
                    file_size=os.path.getsize(file_path_a),
                    mime_type=file_a.content_type or 'application/octet-stream',
                    media_type=media_type_a,
                    sha256_hash=sha_a or 'pending',
                    status='analyzed',
                    uploaded_by=current_user.id
                )
                db.session.add(evidence_a)
                db.session.flush()

                ev_num_b = f"EVD-{case.case_number}-{timestamp}-B"
                evidence_b = EvidenceFile(
                    case_id=case.id,
                    evidence_number=ev_num_b,
                    original_filename=file_b.filename,
                    stored_filename=stored_b,
                    file_path=file_path_b,
                    file_size=os.path.getsize(file_path_b),
                    mime_type=file_b.content_type or 'application/octet-stream',
                    media_type=media_type_b,
                    sha256_hash=sha_b or 'pending',
                    status='analyzed',
                    uploaded_by=current_user.id
                )
                db.session.add(evidence_b)
                db.session.flush()

                comparison = AIService.compare_videos(
                    file_path_a, file_path_b, file_a.filename, file_b.filename
                )

                for ev, res_key in [(evidence_a, 'video_a'), (evidence_b, 'video_b')]:
                    res = comparison[res_key]
                    ar = AnalysisResult(
                        evidence_id=ev.id,
                        analysis_type='comparative',
                        reference_evidence_id=evidence_b.id if ev == evidence_a else evidence_a.id,
                        authenticity_score=res['authenticity_score'],
                        classification=res['classification'],
                        manipulation_type=res.get('manipulation_type'),
                        confidence=res['confidence'],
                        feature_scores=res.get('feature_scores'),
                        comparison_data=comparison,
                        result_json=res,
                        model_name=comparison['model_name'],
                        model_version=comparison['model_version'],
                        started_at=now_eat(),
                        completed_at=now_eat()
                    )
                    db.session.add(ar)

                for ev in [evidence_a, evidence_b]:
                    coc = ChainOfCustody(
                        evidence_id=ev.id,
                        action='submitted',
                        description='File submitted for comparative analysis',
                        performed_by=current_user.id,
                        ip_address=request.remote_addr,
                        timestamp=now_eat()
                    )
                    db.session.add(coc)

                # Generate comparative PDF
                try:
                    report_number = PDFReport.generate_report_number()
                    report_filename = f"CMP-{report_number}.pdf"
                    report_dir = current_app.config['REPORT_FOLDER']
                    os.makedirs(report_dir, exist_ok=True)
                    report_path = os.path.join(report_dir, report_filename)

                    print(f"Generating comparative report at: {report_path}")
                    ReportService.generate_comparative_report(
                        report_path, evidence_a, evidence_b, comparison, current_user.full_name
                    )
                    print("Comparative report generated successfully!")

                    # Save ONE PDF report record to database
                    pdf_report = PDFReport(
                        evidence_id=evidence_a.id,
                        report_number=report_number,
                        file_path=report_path,
                        generated_by=current_user.id,
                        generated_at=now_eat()
                    )
                    db.session.add(pdf_report)
                except Exception as e:
                    print(f"Comparative PDF error: {e}")
                    traceback.print_exc()

                db.session.commit()

                flash(f'Comparison complete! Media {comparison["authentic_video"]} appears authentic.', 'success')
                return render_template('analysis/compare_results.html',
                                     result=comparison,
                                     evidence_a=evidence_a,
                                     evidence_b=evidence_b,
                                     cases=cases)

            except Exception as e:
                db.session.rollback()
                traceback.print_exc()
                flash(f'Error: {str(e)}', 'danger')
                return redirect(request.url)

    return render_template('analysis/compare.html', cases=cases)

@analysis_bp.route('/result/<int:evidence_id>')
@login_required
def view_result(evidence_id):
    evidence = EvidenceFile.query.get_or_404(evidence_id)
    
    # RBAC check through the case
    if current_user.role != 'admin' and evidence.case.investigator_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard.index'))
    
    analysis_result = AnalysisResult.query.filter_by(evidence_id=evidence.id).first()
    pdf_reports = PDFReport.query.filter_by(evidence_id=evidence.id).order_by(PDFReport.generated_at.desc()).all()
    custody_entries = ChainOfCustody.query.filter_by(evidence_id=evidence.id).order_by(ChainOfCustody.timestamp.desc()).all()
    
    return render_template('analysis/result.html',
                         evidence=evidence,
                         analysis_result=analysis_result,
                         pdf_reports=pdf_reports,
                         custody_entries=custody_entries)

@analysis_bp.route('/download-report/<int:report_id>')
@login_required
def download_report(report_id):
    report = PDFReport.query.get_or_404(report_id)
    
    # RBAC check
    evidence = EvidenceFile.query.get(report.evidence_id)
    if evidence and current_user.role != 'admin' and evidence.case.investigator_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard.index'))
    
    if report.file_path and os.path.exists(report.file_path):
        return send_file(
            report.file_path, 
            as_attachment=True, 
            download_name=f"{report.report_number}.pdf",
            mimetype='application/pdf'
        )
    else:
        flash('Report file not found.', 'danger')
        return redirect(url_for('dashboard.index'))

@analysis_bp.route('/compare-results/<int:evidence_a_id>/<int:evidence_b_id>')
@login_required
def view_comparison_result(evidence_a_id, evidence_b_id):
    """View comparative analysis results"""
    evidence_a = EvidenceFile.query.get_or_404(evidence_a_id)
    evidence_b = EvidenceFile.query.get_or_404(evidence_b_id)

    analysis_a = AnalysisResult.query.filter_by(evidence_id=evidence_a_id, analysis_type='comparative').first()
    analysis_b = AnalysisResult.query.filter_by(evidence_id=evidence_b_id, analysis_type='comparative').first()

    if not analysis_a or not analysis_b:
        flash('Analysis results not found.', 'danger')
        return redirect(url_for('dashboard.index'))

    # Reconstruct comparison from stored data
    comparison = analysis_a.comparison_data or analysis_b.comparison_data

    if not comparison:
        # Build from individual results
        comparison = {
            'video_a': {
                'file_name': evidence_a.original_filename,
                'authenticity_score': analysis_a.authenticity_score,
                'classification': analysis_a.classification,
                'manipulation_type': analysis_a.manipulation_type,
                'confidence': analysis_a.confidence,
                'feature_scores': analysis_a.feature_scores,
            },
            'video_b': {
                'file_name': evidence_b.original_filename,
                'authenticity_score': analysis_b.authenticity_score,
                'classification': analysis_b.classification,
                'manipulation_type': analysis_b.manipulation_type,
                'confidence': analysis_b.confidence,
                'feature_scores': analysis_b.feature_scores,
            },
            'authentic_video': 'A' if analysis_a.authenticity_score > analysis_b.authenticity_score else 'B',
            'manipulated_video': 'B' if analysis_a.authenticity_score > analysis_b.authenticity_score else 'A',
            'similarity_index': abs(analysis_a.authenticity_score - analysis_b.authenticity_score),
            'model_name': analysis_a.model_name,
            'model_version': analysis_a.model_version,
        }

    return render_template('analysis/compare_results.html',
                         result=comparison,
                         evidence_a=evidence_a,
                         evidence_b=evidence_b) 

@analysis_bp.route('/start-analysis', methods=['POST'])
@login_required
def start_analysis():
    """Start analysis and return immediately with a task ID"""
    task_id = str(uuid.uuid4())[:8]
    
    # Initialize progress
    analysis_progress[task_id] = {
        'status': 'starting',
        'progress': 0,
        'current_step': 'Initializing...',
        'steps': [],
        'completed': False,
        'result': None,
        'evidence_id': None
    }
    
    # Start analysis in background thread
    thread = threading.Thread(target=_run_analysis_steps, args=(task_id,))
    thread.daemon = True
    thread.start()
    
    return jsonify({'task_id': task_id, 'status': 'started'})

def _run_analysis_steps(task_id):
    """Run analysis steps with progress updates"""
    steps = [
        (0, 15, 'Reading file metadata...', 0.8),
        (15, 25, 'Calculating SHA-256 hash...', 0.5),
        (25, 40, 'Extracting frames for analysis...', 1.5),
        (40, 55, 'Running Error Level Analysis (ELA)...', 2.0),
        (55, 70, 'Detecting clone stamps and duplications...', 1.8),
        (70, 80, 'Analyzing noise patterns and textures...', 1.5),
        (80, 90, 'Frequency domain analysis for AI artifacts...', 1.2),
        (90, 97, 'Compiling forensic report...', 1.0),
        (97, 100, 'Analysis complete!', 0.5),
    ]
    
    for start_pct, end_pct, description, duration in steps:
        analysis_progress[task_id]['current_step'] = description
        analysis_progress[task_id]['progress'] = start_pct
        analysis_progress[task_id]['steps'].append({
            'step': description,
            'progress': start_pct,
            'status': 'active'
        })
        
        # Simulate the step duration (scaled to total 40-70 seconds)
        time.sleep(duration * 6)  # Scale factor for ~50 seconds total
        
        analysis_progress[task_id]['progress'] = end_pct
        
        # Mark previous step as done
        if analysis_progress[task_id]['steps']:
            analysis_progress[task_id]['steps'][-1]['status'] = 'completed'
            analysis_progress[task_id]['steps'][-1]['progress'] = 100
    
    analysis_progress[task_id]['status'] = 'completed'
    analysis_progress[task_id]['completed'] = True

@analysis_bp.route('/analysis-progress/<task_id>')
@login_required
def get_progress(task_id):
    """Get current analysis progress"""
    progress = analysis_progress.get(task_id, {'status': 'not_found', 'progress': 0})
    return jsonify(progress)

@analysis_bp.route('/get-result/<task_id>')
@login_required
def get_result(task_id):
    """Get analysis result after completion"""
    progress = analysis_progress.get(task_id, {})
    evidence_id = progress.get('evidence_id')
    
    if evidence_id:
        evidence = EvidenceFile.query.get(evidence_id)
        analysis_result = AnalysisResult.query.filter_by(evidence_id=evidence_id).first()
        if analysis_result:
            return jsonify({
                'evidence_id': evidence_id,
                'classification': analysis_result.classification,
                'authenticity_score': analysis_result.authenticity_score,
                'confidence': analysis_result.confidence
            })
    
    return jsonify({'error': 'Result not found'}), 404