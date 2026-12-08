# backend/swagger_auto_schema.py

from drf_yasg.inspectors import SwaggerAutoSchema

# ============================================================
# DOCUMENTATION DES REPONSES PDF
# ============================================================

class PDFSwaggerAutoSchema(SwaggerAutoSchema):
    """
    Documentation Swagger des API retournant
    un document PDF.

    Succès : application/pdf.
    Erreurs : application/json.
    """

    def get_produces(self):

        return [
            "application/pdf",
            "application/json",
        ]
        
        