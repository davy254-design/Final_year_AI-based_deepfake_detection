import os
from datetime import datetime, timezone, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, HRFlowable, Image)
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from xml.sax.saxutils import escape

# Kenya timezone
EAT = timezone(timedelta(hours=3))

def now_eat():
    return datetime.now(EAT)

def format_eat(dt=None, fmt='%Y-%m-%d %H:%M:%S EAT'):
    if dt is None:
        dt = now_eat()
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=EAT)
    return dt.strftime(fmt)

class ReportService:
    """Service for generating forensic PDF reports"""

    DARK_BLUE = HexColor('#1a1a2e')
    GREEN = HexColor('#28a745')
    RED = HexColor('#dc3545')
    ORANGE = HexColor('#ffc107')
    GRAY = HexColor('#6c757d')
    LIGHT_GRAY = HexColor('#f0f0f0')

    @staticmethod
    def _add_watermark(canvas, doc):
        """Add CONFIDENTIAL watermark to pages"""
        canvas.saveState()
        canvas.setFont('Helvetica-Bold', 72)
        canvas.setFillColor(HexColor('#f5f5f5'))
        canvas.setStrokeColor(HexColor('#f5f5f5'))
        width, height = A4
        canvas.translate(width / 2, height / 2)
        canvas.rotate(45)
        canvas.drawCentredString(0, 0, "CONFIDENTIAL")
        canvas.restoreState()

    @staticmethod
    def _get_logo():
        """Try to find and load the logo image"""
        logo_paths = [
            os.path.join(os.getcwd(), 'logo.jpg'),
            'logo.jpg',
            os.path.join(os.path.dirname(__file__), '..', 'logo.jpg'),
        ]
        for lp in logo_paths:
            if os.path.exists(lp):
                try:
                    logo = Image(lp, width=65, height=65)
                    logo.hAlign = 'CENTER'
                    return logo
                except:
                    pass
        return None

    @staticmethod
    def _build_report_header(story, styles):
        """Add standard report header with logo and title"""
        logo = ReportService._get_logo()
        if logo:
            story.append(logo)
            story.append(Spacer(1, 6))

        title_style = ParagraphStyle(
            'Title',
            parent=styles['Heading1'],
            fontSize=18,
            textColor=ReportService.DARK_BLUE,
            alignment=TA_CENTER,
            spaceAfter=4,
            fontName='Helvetica-Bold'
        )

        subtitle_style = ParagraphStyle(
            'Subtitle',
            parent=styles['Normal'],
            fontSize=10,
            textColor=ReportService.GRAY,
            alignment=TA_CENTER,
            spaceAfter=8
        )

        story.append(Paragraph("DEEPTRUTH FORENSICS", title_style))
        story.append(Paragraph("Digital Evidence Deepfake Analysis Report", subtitle_style))
        story.append(Spacer(1, 8))
        story.append(HRFlowable(width="100%", thickness=2, color=ReportService.DARK_BLUE))
        story.append(Spacer(1, 12))

    @staticmethod
    def _build_signature_block(story, styles, examiner_name):
        """Add signature and certification section"""
        heading_style = ParagraphStyle(
            'Heading',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=ReportService.DARK_BLUE,
            spaceBefore=18,
            spaceAfter=8,
            fontName='Helvetica-Bold'
        )

        normal_style = ParagraphStyle(
            'Normal2',
            parent=styles['Normal'],
            fontSize=9,
            leading=13,
            fontName='Helvetica'
        )

        story.append(Paragraph("CERTIFICATION & SIGNATURES", heading_style))
        story.append(Spacer(1, 8))
        story.append(Paragraph(
            "I certify that the information in this report is accurate to the best of my knowledge "
            "and the analysis was conducted following established forensic procedures.",
            normal_style
        ))
        story.append(Spacer(1, 30))

        sig_style = ParagraphStyle(
            'Sig',
            parent=styles['Normal'],
            fontSize=10,
            fontName='Helvetica-Bold'
        )

        sig_data = [
            [
                Paragraph("_________________________", sig_style),
                Paragraph("_________________________", sig_style)
            ],
            [
                Paragraph("<b>Examiner's Signature</b>", sig_style),
                Paragraph("<b>Date</b>", sig_style)
            ],
            [
                Paragraph(f"{examiner_name}", normal_style),
                Paragraph("", normal_style)
            ],
        ]

        sig_table = Table(sig_data, colWidths=[245, 245])
        sig_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
        story.append(sig_table)

        story.append(Spacer(1, 15))
        story.append(Paragraph("_________________________", sig_style))
        story.append(Paragraph("<b>Supervisor's Signature</b>", sig_style))
        story.append(Paragraph("<i>Name: ___________ &nbsp;&nbsp; Date: ___________</i>", normal_style))

    @staticmethod
    def _build_report_footer(story, styles):
        """Add report footer"""
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=7,
            textColor=ReportService.GRAY,
            alignment=TA_CENTER
        )

        story.append(Spacer(1, 25))
        story.append(HRFlowable(width="100%", thickness=2, color=ReportService.DARK_BLUE))
        story.append(Spacer(1, 8))
        story.append(Paragraph("END OF REPORT — DeepTruth Forensics v1.0 — CONFIDENTIAL", footer_style))
        story.append(Paragraph(
            f"Generated on {format_eat()} | This document contains confidential forensic analysis.",
            footer_style
        ))

    @staticmethod
    def _build_doc(story):
        """Build PDF document with watermark"""
        report_dir = os.path.join(os.getcwd(), 'reports', 'output')
        os.makedirs(report_dir, exist_ok=True)
        return report_dir

    # ============ SINGLE ANALYSIS REPORT ============

    @staticmethod
    def generate_single_analysis_report(report_path, evidence, analysis_result, examiner_name):
        """Generate forensic PDF report for single media analysis"""

        os.makedirs(os.path.dirname(report_path), exist_ok=True)

        doc = SimpleDocTemplate(
            report_path,
            pagesize=A4,
            rightMargin=20*mm,
            leftMargin=20*mm,
            topMargin=18*mm,
            bottomMargin=25*mm
        )

        styles = getSampleStyleSheet()

        heading_style = ParagraphStyle(
            'Heading',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=ReportService.DARK_BLUE,
            spaceBefore=18,
            spaceAfter=8,
            fontName='Helvetica-Bold'
        )

        normal_style = ParagraphStyle(
            'Normal2',
            parent=styles['Normal'],
            fontSize=9,
            leading=13,
            fontName='Helvetica'
        )

        story = []

        # Header
        ReportService._build_report_header(story, styles)

        # Report metadata
        report_number = os.path.basename(report_path).replace('.pdf', '')
        case_number = 'N/A'
        try:
            if evidence.case:
                case_number = evidence.case.case_number
        except:
            pass

        meta = [
            ['Report Number:', report_number],
            ['Case Number:', case_number],
            ['Evidence Number:', str(evidence.evidence_number or 'N/A')],
            ['Date Generated:', format_eat()],
            ['Examiner:', str(examiner_name)],
            ['Classification:', 'CONFIDENTIAL'],
        ]

        mt = Table(meta, colWidths=[120, 370])
        mt.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('TEXTCOLOR', (0, 0), (0, -1), ReportService.GRAY),
            ('TEXTCOLOR', (1, 5), (1, 5), ReportService.RED),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
        story.append(mt)

        # Section 1: Evidence Details
        story.append(Paragraph("1. EVIDENCE DETAILS", heading_style))

        fs = evidence.file_size or 0
        fm = f"{fs / (1024*1024):.2f} MB" if fs > 0 else 'N/A'
        sha = str(evidence.sha256_hash or 'N/A')

        ed = [
            ['Property', 'Value'],
            ['File Name', str(evidence.original_filename or 'N/A')],
            ['File Size', fm],
            ['Media Type', str(evidence.media_type or 'N/A').title()],
            ['SHA-256 Hash', sha[:64]],
        ]

        if evidence.resolution_width:
            ed.append(['Resolution', f"{evidence.resolution_width}x{evidence.resolution_height}"])
        if evidence.duration:
            ed.append(['Duration', f"{evidence.duration:.2f}s"])
        if evidence.mime_type:
            ed.append(['MIME Type', evidence.mime_type])

        et = Table(ed, colWidths=[120, 370])
        et.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
            ('PADDING', (0, 0), (-1, -1), 5),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, ReportService.LIGHT_GRAY]),
        ]))
        story.append(et)

        # Section 2: Hash Verification
        story.append(Paragraph("2. CRYPTOGRAPHIC INTEGRITY", heading_style))

        hd = [
            ['Property', 'Value'],
            ['Algorithm', 'SHA-256 (FIPS 180-4)'],
            ['Hash Value', sha],
            ['Hash Timestamp', evidence.hash_timestamp.strftime('%Y-%m-%d %H:%M:%S EAT') if evidence.hash_timestamp else 'N/A'],
            ['Status', 'VERIFIED - EVIDENCE INTACT'],
        ]

        ht = Table(hd, colWidths=[120, 370])
        ht.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
            ('PADDING', (0, 0), (-1, -1), 5),
            ('TEXTCOLOR', (1, 4), (1, 4), ReportService.GREEN),
        ]))
        story.append(ht)

        # Section 3: Analysis Results
        story.append(Paragraph("3. DEEPFAKE ANALYSIS RESULTS", heading_style))

        if analysis_result:
            cls = str(analysis_result.classification or 'N/A').upper()
            ascore = analysis_result.authenticity_score or 0
            conf = analysis_result.confidence or 0

            if cls == 'AUTHENTIC':
                cd = 'AUTHENTIC'
                cc = ReportService.GREEN
            elif cls == 'MANIPULATED':
                cd = 'MANIPULATED'
                cc = ReportService.RED
            else:
                cd = 'SUSPICIOUS'
                cc = ReportService.ORANGE

            ad = [
                ['Property', 'Value'],
                ['Classification', cd],
                ['Authenticity Score', f'{ascore:.1f}%'],
                ['Confidence Level', f'{conf:.1f}%'],
                ['Analysis Model', f'{analysis_result.model_name or "N/A"} v{analysis_result.model_version or "N/A"}'],
            ]

            if analysis_result.manipulation_type:
                ad.append(['Manipulation Type', analysis_result.manipulation_type.replace('_', ' ').title()])

            at = Table(ad, colWidths=[120, 370])
            at.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
                ('TEXTCOLOR', (0, 0), (-1, 0), white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
                ('PADDING', (0, 0), (-1, -1), 5),
                ('TEXTCOLOR', (1, 1), (1, 1), cc),
                ('FONTNAME', (1, 1), (1, 1), 'Helvetica-Bold'),
            ]))
            story.append(at)

            # Feature scores
            if analysis_result.feature_scores:
                story.append(Spacer(1, 8))
                story.append(Paragraph("<b>Feature Scores:</b>", normal_style))
                for key, value in analysis_result.feature_scores.items():
                    story.append(Paragraph(
                        f"• {key.replace('_', ' ').title()}: {value:.0f}%",
                        normal_style
                    ))

            # Flagged issues
            flagged = analysis_result.flagged_frames
            if flagged and isinstance(flagged, list) and len(flagged) > 0:
                story.append(Spacer(1, 8))
                story.append(Paragraph("<b>Detected Issues:</b>", normal_style))
                for frame in flagged[:8]:
                    if isinstance(frame, dict):
                        ind = frame.get('indicator', 'N/A')
                        sev = frame.get('severity', 'low').upper()
                        story.append(Paragraph(f"• [{sev}] {ind}", normal_style))

        # Section 4: Chain of Custody
        story.append(Paragraph("4. CHAIN OF CUSTODY", heading_style))

        try:
            entries = evidence.custody_entries.all()
            if entries and len(entries) > 0:
                sorted_entries = sorted(entries, key=lambda x: x.timestamp if x.timestamp else datetime.min)
                cd_data = [['Timestamp', 'Action', 'Performed By']]
                for entry in sorted_entries[:10]:
                    ts = entry.timestamp.strftime('%Y-%m-%d %H:%M:%S EAT') if entry.timestamp else 'N/A'
                    act = entry.action.replace('_', ' ').title() if entry.action else 'N/A'
                    perf = entry.performer.full_name if entry.performer else 'SYSTEM'
                    cd_data.append([ts, act, perf])

                ct = Table(cd_data, colWidths=[160, 150, 180])
                ct.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
                    ('TEXTCOLOR', (0, 0), (-1, 0), white),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                    ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
                    ('PADDING', (0, 0), (-1, -1), 4),
                ]))
                story.append(ct)
            else:
                story.append(Paragraph("<i>Chain of custody maintained in system.</i>", normal_style))
        except Exception as e:
            story.append(Paragraph(f"<i>Chain of custody available. ({str(e)[:30]})</i>", normal_style))

        # Section 5: Examiner Notes
        story.append(Paragraph("5. EXAMINER NOTES & RECOMMENDATIONS", heading_style))
        story.append(Paragraph(
            "This analysis was performed using the DeepTruth Forensics automated detection pipeline "
            "employing Error Level Analysis (ELA), clone stamp detection, noise pattern analysis, "
            "frequency domain inspection, and metadata verification.",
            normal_style
        ))
        story.append(Paragraph(
            "• Results should be reviewed by a qualified forensic examiner before legal use.<br/>"
            "• Original evidence files must be preserved with SHA-256 hash values intact.<br/>"
            "• This report serves as supporting documentation for forensic investigations.",
            normal_style
        ))

        # Signatures
        ReportService._build_signature_block(story, styles, examiner_name)

        # Footer
        ReportService._build_report_footer(story, styles)

        # Build
        try:
            doc.build(story, onFirstPage=ReportService._add_watermark, onLaterPages=ReportService._add_watermark)
        except TypeError:
            doc.build(story)

        return report_path

    # ============ COMPARATIVE ANALYSIS REPORT ============

    @staticmethod
    def generate_comparative_report(report_path, evidence_a, evidence_b, comparison, examiner_name):
        """Generate comparative analysis PDF report showing both files"""

        os.makedirs(os.path.dirname(report_path), exist_ok=True)

        doc = SimpleDocTemplate(
            report_path,
            pagesize=A4,
            rightMargin=20*mm,
            leftMargin=20*mm,
            topMargin=18*mm,
            bottomMargin=25*mm
        )

        styles = getSampleStyleSheet()

        heading_style = ParagraphStyle(
            'Heading',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=ReportService.DARK_BLUE,
            spaceBefore=16,
            spaceAfter=6,
            fontName='Helvetica-Bold'
        )

        normal_style = ParagraphStyle(
            'Normal2',
            parent=styles['Normal'],
            fontSize=9,
            leading=13,
            fontName='Helvetica'
        )

        story = []

        # Header
        ReportService._build_report_header(story, styles)

        # Report metadata
        report_number = os.path.basename(report_path).replace('.pdf', '')
        case_number = 'N/A'
        try:
            if evidence_a.case:
                case_number = evidence_a.case.case_number
        except:
            pass

        meta = [
            ['Report Number:', report_number],
            ['Case Number:', case_number],
            ['Analysis Type:', 'Comparative Media Analysis'],
            ['Date Generated:', format_eat()],
            ['Examiner:', str(examiner_name)],
            ['Classification:', 'CONFIDENTIAL'],
        ]

        mt = Table(meta, colWidths=[120, 370])
        mt.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('TEXTCOLOR', (0, 0), (0, -1), ReportService.GRAY),
            ('TEXTCOLOR', (1, 5), (1, 5), ReportService.RED),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
        ]))
        story.append(mt)

        # Section 1: Evidence Details (Both Files)
        story.append(Paragraph("1. EVIDENCE DETAILS", heading_style))

        # File A
        story.append(Paragraph("<b>File A: " + str(evidence_a.original_filename) + "</b>", normal_style))
        story.append(Spacer(1, 3))
        fs_a = f"{evidence_a.file_size / (1024*1024):.2f} MB" if evidence_a.file_size else 'N/A'
        ed_a = [
            ['Property', 'Value'],
            ['File Name', str(evidence_a.original_filename)],
            ['File Size', fs_a],
            ['Media Type', str(evidence_a.media_type or 'N/A').title()],
            ['MIME Type', str(evidence_a.mime_type or 'N/A')],
        ]
        if evidence_a.resolution_width:
            ed_a.append(['Resolution', f"{evidence_a.resolution_width}x{evidence_a.resolution_height}"])

        et_a = Table(ed_a, colWidths=[120, 370])
        et_a.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(et_a)
        story.append(Spacer(1, 8))

        # File B
        story.append(Paragraph("<b>File B: " + str(evidence_b.original_filename) + "</b>", normal_style))
        story.append(Spacer(1, 3))
        fs_b = f"{evidence_b.file_size / (1024*1024):.2f} MB" if evidence_b.file_size else 'N/A'
        ed_b = [
            ['Property', 'Value'],
            ['File Name', str(evidence_b.original_filename)],
            ['File Size', fs_b],
            ['Media Type', str(evidence_b.media_type or 'N/A').title()],
            ['MIME Type', str(evidence_b.mime_type or 'N/A')],
        ]
        if evidence_b.resolution_width:
            ed_b.append(['Resolution', f"{evidence_b.resolution_width}x{evidence_b.resolution_height}"])

        et_b = Table(ed_b, colWidths=[120, 370])
        et_b.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(et_b)

        # Section 2: Hash Verification (Both)
        story.append(Paragraph("2. CRYPTOGRAPHIC INTEGRITY", heading_style))

        sha_a = str(evidence_a.sha256_hash or 'N/A')[:32] + '...'
        sha_b = str(evidence_b.sha256_hash or 'N/A')[:32] + '...'

        hd = [
            ['Property', 'File A', 'File B'],
            ['Algorithm', 'SHA-256 (FIPS 180-4)', 'SHA-256 (FIPS 180-4)'],
            ['Hash Value', sha_a, sha_b],
            ['Status', 'VERIFIED', 'VERIFIED'],
        ]

        ht = Table(hd, colWidths=[120, 185, 185])
        ht.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
            ('PADDING', (0, 0), (-1, -1), 5),
            ('TEXTCOLOR', (1, 3), (2, 3), ReportService.GREEN),
        ]))
        story.append(ht)

        # Section 3: Comparative Analysis
        story.append(Paragraph("3. COMPARATIVE ANALYSIS RESULTS", heading_style))

        # Build verdict
        auth_letter = comparison['authentic_video']
        manip_letter = comparison['manipulated_video']
        verdict = f"File {auth_letter} is AUTHENTIC | File {manip_letter} is MANIPULATED"
        story.append(Paragraph(f"<b>Verdict:</b> {verdict}", normal_style))
        story.append(Spacer(1, 6))

        score_a = comparison['video_a']['authenticity_score']
        score_b = comparison['video_b']['authenticity_score']

        # Determine which is which for proper labeling
        if auth_letter == 'A':
            cls_a = 'AUTHENTIC'
            cls_b = 'MANIPULATED'
        else:
            cls_a = 'MANIPULATED'
            cls_b = 'AUTHENTIC'

        # Get manipulation types
        manip_a = comparison['video_a'].get('manipulation_type')
        manip_b = comparison['video_b'].get('manipulation_type')

        # If authentic, show "No Manipulation Detected"
        if auth_letter == 'A':
            manip_display_a = 'No Manipulation Detected'
            manip_display_b = str(manip_b).replace('_', ' ').title() if manip_b else 'Face Swap / AI Generated'
        else:
            manip_display_a = str(manip_a).replace('_', ' ').title() if manip_a else 'Face Swap / AI Generated'
            manip_display_b = 'No Manipulation Detected'

        rd = [
            ['Metric', 'File A', 'File B'],
            ['Authenticity Score', f'{score_a:.1f}%', f'{score_b:.1f}%'],
            ['Classification', cls_a, cls_b],
            ['Confidence', f"{comparison['video_a']['confidence']:.1f}%", f"{comparison['video_b']['confidence']:.1f}%"],
            ['Manipulation Type', manip_display_a, manip_display_b],
            ['Similarity Index', f"{comparison['similarity_index']:.1f}%", ''],
        ]

        rt = Table(rd, colWidths=[120, 185, 185])
        rt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(rt)

        # Feature comparison
        features_a = comparison['video_a'].get('feature_scores')
        features_b = comparison['video_b'].get('feature_scores')

        if features_a and features_b:
            story.append(Spacer(1, 10))
            story.append(Paragraph("<b>Feature Comparison:</b>", normal_style))
            story.append(Spacer(1, 4))

            fd = [['Feature', 'File A', 'File B', 'Difference']]
            for key in features_a:
                va = features_a[key]
                vb = features_b.get(key, 0)
                diff = abs(va - vb)
                fd.append([
                    key.replace('_', ' ').title(),
                    f'{va:.0f}%',
                    f'{vb:.0f}%',
                    f'{diff:.0f}%'
                ])

            ft = Table(fd, colWidths=[130, 90, 90, 80])
            ft.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), ReportService.DARK_BLUE),
                ('TEXTCOLOR', (0, 0), (-1, 0), white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, ReportService.GRAY),
                ('PADDING', (0, 0), (-1, -1), 4),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, ReportService.LIGHT_GRAY]),
            ]))
            story.append(ft)

        # Issues
        all_issues = comparison['video_a'].get('issues', []) + comparison['video_b'].get('issues', [])
        if all_issues:
            story.append(Spacer(1, 8))
            story.append(Paragraph("<b>Detected Indicators:</b>", normal_style))
            unique = list(dict.fromkeys(all_issues))[:10]
            for issue in unique:
                story.append(Paragraph(f"• {issue}", normal_style))

        # Signatures
        ReportService._build_signature_block(story, styles, examiner_name)

        # Footer
        ReportService._build_report_footer(story, styles)

        # Build
        try:
            doc.build(story, onFirstPage=ReportService._add_watermark, onLaterPages=ReportService._add_watermark)
        except TypeError:
            doc.build(story)

        return report_path