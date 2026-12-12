def read_text(image):
    try:
        from paddleocr import PaddleOCR
        global _engine
        try: _engine
        except NameError: _engine=PaddleOCR(use_angle_cls=False,lang='en',show_log=False)
        result=_engine.ocr(image,cls=False) or []
        return [str(row[1][0]) for page in result for row in (page or []) if row and row[1][1]>.45]
    except Exception:
        # OCR is optional; OpenCV remains available for visual motion cues.
        return []
