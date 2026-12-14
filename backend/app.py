"""Flask adapter (pip install Flask); offline standard-library adapter in server.py."""
import os
from pathlib import Path
from flask import Flask,request,jsonify,send_from_directory
from .api import API
from .store import ROOT,DEFAULT

def create_app(db=None):
    app=Flask(__name__,static_folder=None); api=API(db or os.environ.get('BOOKFIND_DB',str(DEFAULT))); app.config['MAX_CONTENT_LENGTH']=65536
    @app.route('/api/<path:route>',methods=['GET','POST','PATCH','DELETE'])
    def endpoint(route):
        status,data=api.handle(request.method,'/api/'+route,request.args,request.get_json(silent=True));return jsonify(data),status
    @app.route('/')
    def index():return send_from_directory(ROOT/'frontend','index.html')
    @app.route('/<path:asset>')
    def static(asset):return send_from_directory(ROOT/'frontend',asset)
    return app
if __name__=='__main__':create_app().run(host='127.0.0.1',port=int(os.environ.get('PORT','8000')))
