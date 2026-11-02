from django.http import HttpResponse
from django.urls import path


def index(_request):
    return HttpResponse("hello\n")


urlpatterns = [path("", index)]
