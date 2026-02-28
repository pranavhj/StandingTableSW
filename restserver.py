from flask import Flask, jsonify
import logging
from logging import Formatter, FileHandler

app = Flask(__name__)

#Define a sample route

@app.route('/hello',methods=['GET'])
def hello():
    return jsonify(message='Hello world!')

if __name__ == '__main__':
    file_handler = FileHandler('output.log')
    handler = logging.StreamHandler()
    file_handler.setLevel(logging.DEBUG)
    handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(Formatter('%(asctime)s %(levelname)s %(message)s '
                                        '[in %(pathname)s:%(lineno)d]'
                            ))
    handler.setFormatter(Formatter('%(asctime)s %(levelname)s %(message)s '
                                        '[in %(pathname)s:%(lineno)d]'
                            ))
    app.logger.addHandler(handler)
    app.logger.addHandler(file_handler)
    app.logger.error('first test message')
    app.run(host='0.0.0.0',port=5005,debug=True)