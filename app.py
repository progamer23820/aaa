from flask import Flask, request, jsonify, send_file, render_template_string
from flask_cors import CORS
from pytube import YouTube
import os
import tempfile
import logging
from datetime import datetime
import re

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Create a temporary directory for downloads
TEMP_DIR = tempfile.mkdtemp()

# Get port from environment variable (for cloud deployment)
PORT = int(os.environ.get('PORT', 5000))

def sanitize_filename(filename):
    """Remove or replace invalid characters in filename"""
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    filename = filename.replace('\n', ' ').replace('\r', ' ')
    return filename[:100]

def get_quality_stream(yt, quality_preference):
    """Get the appropriate stream based on quality preference"""
    try:
        streams = yt.streams.filter(progressive=True, file_extension='mp4')
        
        if quality_preference == 'highest':
            return streams.order_by('resolution').desc().first()
        elif quality_preference == 'lowest':
            return streams.order_by('resolution').asc().first()
        else:
            specific_stream = streams.filter(res=quality_preference).first()
            if specific_stream:
                return specific_stream
            return streams.order_by('resolution').desc().first()
    except Exception as e:
        logger.error(f"Error getting quality stream: {e}")
        return yt.streams.filter(file_extension='mp4').first()

# HTML template embedded in Python (so we only need one file)
HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>YouTube Video Downloader</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 20px;
        }

        .container {
            background: white;
            padding: 40px;
            border-radius: 15px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            width: 100%;
            max-width: 600px;
            margin-top: 50px;
        }

        .header {
            text-align: center;
            margin-bottom: 30px;
        }

        .header h1 {
            color: #333;
            font-size: 2.5em;
            margin-bottom: 10px;
        }

        .header p {
            color: #666;
            font-size: 1.1em;
        }

        .disclaimer {
            background: #fff3cd;
            border: 1px solid #ffeaa7;
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 30px;
            color: #856404;
        }

        .disclaimer h3 {
            margin-bottom: 10px;
            color: #d63384;
        }

        .input-group {
            margin-bottom: 25px;
        }

        .input-group label {
            display: block;
            margin-bottom: 8px;
            font-weight: 600;
            color: #333;
        }

        .url-input {
            width: 100%;
            padding: 15px;
            border: 2px solid #e1e5e9;
            border-radius: 8px;
            font-size: 16px;
            transition: border-color 0.3s ease;
        }

        .url-input:focus {
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }

        .quality-group {
            margin-bottom: 25px;
        }

        .quality-select {
            width: 100%;
            padding: 15px;
            border: 2px solid #e1e5e9;
            border-radius: 8px;
            font-size: 16px;
            background: white;
        }

        .download-btn {
            width: 100%;
            padding: 15px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 18px;
            font-weight: 600;
            cursor: pointer;
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }

        .download-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 20px rgba(0,0,0,0.2);
        }

        .download-btn:disabled {
            background: #ccc;
            cursor: not-allowed;
            transform: none;
            box-shadow: none;
        }

        .loading {
            display: none;
            text-align: center;
            margin-top: 20px;
        }

        .spinner {
            border: 4px solid #f3f3f3;
            border-top: 4px solid #667eea;
            border-radius: 50%;
            width: 40px;
            height: 40px;
            animation: spin 1s linear infinite;
            margin: 0 auto 15px;
        }

        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }

        .error-message {
            background: #f8d7da;
            color: #721c24;
            padding: 15px;
            border-radius: 8px;
            margin-top: 15px;
            display: none;
        }

        .success-message {
            background: #d4edda;
            color: #155724;
            padding: 15px;
            border-radius: 8px;
            margin-top: 15px;
            display: none;
        }

        .video-info {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin-top: 20px;
            display: none;
        }

        .video-info h3 {
            margin-bottom: 10px;
            color: #333;
        }

        .video-info p {
            margin-bottom: 5px;
            color: #666;
        }

        @media (max-width: 768px) {
            .container {
                padding: 20px;
                margin-top: 20px;
            }
            
            .header h1 {
                font-size: 2em;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎬 YouTube Downloader</h1>
            <p>Download YouTube videos in MP4 format</p>
        </div>

        <div class="disclaimer">
            <h3>⚠️ Important Disclaimer</h3>
            <p>This tool is intended for downloading videos you own or have explicit permission to download. 
            Downloading copyrighted content without permission may violate YouTube's Terms of Service and 
            copyright laws. Use responsibly and respect content creators' rights.</p>
        </div>

        <form id="downloadForm">
            <div class="input-group">
                <label for="youtube-url">YouTube URL:</label>
                <input 
                    type="url" 
                    id="youtube-url" 
                    class="url-input" 
                    placeholder="https://www.youtube.com/watch?v=..." 
                    required
                >
            </div>

            <div class="quality-group">
                <label for="quality">Video Quality:</label>
                <select id="quality" class="quality-select">
                    <option value="highest">Highest Available</option>
                    <option value="720p">720p (HD)</option>
                    <option value="480p">480p</option>
                    <option value="360p">360p</option>
                    <option value="lowest">Lowest Available</option>
                </select>
            </div>

            <button type="submit" class="download-btn" id="downloadBtn">
                📥 Download Video
            </button>
        </form>

        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>Processing your request...</p>
        </div>

        <div class="error-message" id="errorMessage"></div>
        <div class="success-message" id="successMessage"></div>
        <div class="video-info" id="videoInfo"></div>
    </div>

    <script>
        // Automatically detect if we're running locally or on cloud
        const API_BASE_URL = window.location.origin;

        document.getElementById('downloadForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const url = document.getElementById('youtube-url').value;
            const quality = document.getElementById('quality').value;
            
            hideAllMessages();
            showLoading(true);
            
            try {
                const infoResponse = await fetch(`${API_BASE_URL}/video-info`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ url: url })
                });
                
                if (!infoResponse.ok) {
                    throw new Error('Failed to get video information');
                }
                
                const videoInfo = await infoResponse.json();
                showVideoInfo(videoInfo);
                
                const downloadResponse = await fetch(`${API_BASE_URL}/download`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ 
                        url: url, 
                        quality: quality 
                    })
                });
                
                if (!downloadResponse.ok) {
                    const errorData = await downloadResponse.json();
                    throw new Error(errorData.error || 'Download failed');
                }
                
                const blob = await downloadResponse.blob();
                const downloadUrl = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.style.display = 'none';
                a.href = downloadUrl;
                a.download = videoInfo.title + '.mp4';
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(downloadUrl);
                document.body.removeChild(a);
                
                showSuccess('Video downloaded successfully!');
                
            } catch (error) {
                console.error('Error:', error);
                showError('Error: ' + error.message);
            } finally {
                showLoading(false);
            }
        });

        function showLoading(show) {
            const loading = document.getElementById('loading');
            const btn = document.getElementById('downloadBtn');
            
            if (show) {
                loading.style.display = 'block';
                btn.disabled = true;
                btn.textContent = 'Processing...';
            } else {
                loading.style.display = 'none';
                btn.disabled = false;
                btn.textContent = '📥 Download Video';
            }
        }

        function showError(message) {
            const errorDiv = document.getElementById('errorMessage');
            errorDiv.textContent = message;
            errorDiv.style.display = 'block';
        }

        function showSuccess(message) {
            const successDiv = document.getElementById('successMessage');
            successDiv.textContent = message;
            successDiv.style.display = 'block';
        }

        function showVideoInfo(info) {
            const infoDiv = document.getElementById('videoInfo');
            infoDiv.innerHTML = `
                <h3>Video Information:</h3>
                <p><strong>Title:</strong> ${info.title}</p>
                <p><strong>Duration:</strong> ${info.length} seconds</p>
                <p><strong>Views:</strong> ${info.views ? info.views.toLocaleString() : 'N/A'}</p>
                <p><strong>Author:</strong> ${info.author}</p>
            `;
            infoDiv.style.display = 'block';
        }

        function hideAllMessages() {
            document.getElementById('errorMessage').style.display = 'none';
            document.getElementById('successMessage').style.display = 'none';
            document.getElementById('videoInfo').style.display = 'none';
        }

        document.getElementById('youtube-url').addEventListener('input', function(e) {
            const url = e.target.value;
            const isValid = url.includes('youtube.com/watch') || url.includes('youtu.be/');
            
            if (url && !isValid) {
                e.target.style.borderColor = '#dc3545';
            } else {
                e.target.style.borderColor = '#e1e5e9';
            }
        });
    </script>
</body>
</html>'''

@app.route('/')
def index():
    """Serve the main page"""
    return render_template_string(HTML_TEMPLATE)

@app.route('/video-info', methods=['POST'])
def get_video_info():
    """Get video information without downloading"""
    try:
        data = request.get_json()
        url = data.get('url')
        
        if not url:
            return jsonify({'error': 'URL is required'}), 400
        
        if not ('youtube.com/watch' in url or 'youtu.be/' in url):
            return jsonify({'error': 'Invalid YouTube URL'}), 400
        
        logger.info(f"Getting info for: {url}")
        
        yt = YouTube(url)
        
        info = {
            'title': sanitize_filename(yt.title),
            'author': yt.author,
            'length': yt.length,
            'views': yt.views,
            'description': yt.description[:200] + "..." if len(yt.description) > 200 else yt.description,
            'available_qualities': []
        }
        
        streams = yt.streams.filter(progressive=True, file_extension='mp4')
        for stream in streams:
            if stream.resolution:
                info['available_qualities'].append(stream.resolution)
        
        info['available_qualities'] = sorted(list(set(info['available_qualities'])), 
                                           key=lambda x: int(x.replace('p', '')), 
                                           reverse=True)
        
        return jsonify(info)
        
    except Exception as e:
        logger.error(f"Error getting video info: {e}")
        return jsonify({'error': f'Failed to get video information: {str(e)}'}), 500

@app.route('/download', methods=['POST'])
def download_video():
    """Download video and return file"""
    try:
        data = request.get_json()
        url = data.get('url')
        quality = data.get('quality', 'highest')
        
        if not url:
            return jsonify({'error': 'URL is required'}), 400
        
        if not ('youtube.com/watch' in url or 'youtu.be/' in url):
            return jsonify({'error': 'Invalid YouTube URL'}), 400
        
        logger.info(f"Downloading: {url} with quality: {quality}")
        
        yt = YouTube(url)
        stream = get_quality_stream(yt, quality)
        
        if not stream:
            return jsonify({'error': 'No suitable video stream found'}), 404
        
        safe_title = sanitize_filename(yt.title)
        filename = f"{safe_title}_{quality}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        filepath = os.path.join(TEMP_DIR, filename)
        
        stream.download(output_path=TEMP_DIR, filename=filename)
        
        if not os.path.exists(filepath):
            return jsonify({'error': 'Download failed - file not created'}), 500
        
        return send_file(
            filepath,
            as_attachment=True,
            download_name=f"{safe_title}.mp4",
            mimetype='video/mp4'
        )
        
    except Exception as e:
        logger.error(f"Download error: {e}")
        return jsonify({'error': f'Download failed: {str(e)}'}), 500

@app.route('/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat()
    })

if __name__ == '__main__':
    logger.info(f"Starting server on port {PORT}...")
    app.run(debug=False, host='0.0.0.0', port=PORT)
