from django.contrib import admin
from .models import Document, Rating, Transaction, Visit, VisitLog, VitalReading

admin.site.register(Document)
admin.site.register(Visit)
admin.site.register(VisitLog)
admin.site.register(VitalReading)
admin.site.register(Transaction)
admin.site.register(Rating)
