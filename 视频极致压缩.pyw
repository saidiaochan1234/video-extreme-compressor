import sys
import os
import time
import json
import tempfile
import traceback
import subprocess
import re
import shutil
from functools import lru_cache, partial
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton, QFileDialog, QComboBox,
                             QTextEdit, QGroupBox, QGridLayout, QStyle, QProxyStyle, QButtonGroup,
                             QSystemTrayIcon, QCheckBox, QProgressBar, QListWidget, QListWidgetItem,
                             QAbstractItemView, QRadioButton, QMessageBox, QSizePolicy, QMenu, QAction, QLayout)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QProcess, QSettings, QTimer
from PyQt5.QtGui import QDragEnterEvent, QDropEvent, QTextCursor, QColor, QIcon, QIntValidator
def get_log_path():
    """获取安全的日志写入路径，避免权限问题"""
    app_name = "VideoCompressor_Fish"
    if sys.platform == "win32":
        base_dir = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base_dir = os.path.expanduser("~")
    log_dir = os.path.join(base_dir, app_name)
    if not os.path.exists(log_dir):
        try:
            os.makedirs(log_dir)
        except Exception:
            return os.path.join(tempfile.gettempdir(), f"{app_name}_crash.log")
    return os.path.join(log_dir, "crash_report.log")
def handle_exception(exc_type, exc_value, exc_traceback):
    """全局异常捕获"""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    error_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
    log_path = get_log_path()
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] CRASH REPORT:\n{error_msg}\n{'-'*30}\n")
    except Exception:
        pass
    if QApplication.instance():
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Critical)
        msg.setText("程序发生意外错误")
        msg.setInformativeText(f"日志已保存至: {log_path}")
        msg.exec_()
sys.excepthook = handle_exception

def format_size(size):
    """格式化文件大小为人类可读格式"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024: 
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} TB"

def cleanup_temp_files(temp_files):
    """清理临时文件，处理Windows文件占用问题"""
    for f in temp_files:
        if not os.path.exists(f):
            continue
        try:
            os.remove(f)
        except PermissionError:
            try:
                pending_name = f + ".pending_delete"
                if os.path.exists(pending_name):
                    os.remove(pending_name)
                os.rename(f, pending_name)
            except Exception:
                pass
        except Exception:
            pass
    temp_files.clear()

def cleanup_pending_delete_files():
    """启动时清理所有 .pending_delete 文件"""
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    try:
        for f in os.listdir(base_path):
            if f.endswith('.pending_delete'):
                try:
                    os.remove(os.path.join(base_path, f))
                except Exception:
                    pass
        temp_dir = tempfile.gettempdir()
        for f in os.listdir(temp_dir):
            if f.endswith('.pending_delete'):
                try:
                    os.remove(os.path.join(temp_dir, f))
                except Exception:
                    pass
    except Exception:
        pass

cleanup_pending_delete_files()

@lru_cache(maxsize=4)
def get_bin(name):
    """获取二进制文件路径，优先查找本地目录，其次查找系统环境变量"""
    if sys.platform == "win32" and not name.endswith(".exe"): name += ".exe"
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    local_path = os.path.join(base_path, name)
    if os.path.exists(local_path):
        return local_path
    return name
def get_subprocess_flags():
    """优化：获取子进程启动标志，解决跨平台兼容性并降低优先级"""
    startupinfo = None
    creationflags = 0
    if sys.platform == "win32":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        creationflags = 0x00004000 | subprocess.CREATE_NO_WINDOW
    return startupinfo, creationflags
class FastToolTipStyle(QProxyStyle):
    """加速 ToolTip 显示"""
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 0
        return super().styleHint(hint, option, widget, returnData)
class DropLineEdit(QLineEdit):
    """支持文件拖拽的输入框"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls(): event.acceptProposedAction()
    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if urls: self.setText(urls[0].toLocalFile())
class BatchListWidget(QListWidget):
    """支持拖拽和自定义项的列表控件"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls(): event.acceptProposedAction()
        else: super().dragEnterEvent(event)
    def dragMoveEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls(): event.acceptProposedAction()
        else: super().dragMoveEvent(event)
    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            for url in urls:
                path = url.toLocalFile()
                if os.path.isfile(path): self.add_file_item(path)
        else:
            super().dropEvent(event)
    def add_file_item(self, path):
        if self.findItems(path, Qt.MatchExactly):
            return
        item = QListWidgetItem(path, self)
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(5, 2, 5, 2)
        lbl = QLabel(path)
        btn = QPushButton("—")
        btn.setFixedSize(10, 15)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("QPushButton { color: red; font-weight: bold; font-size: 10px; border: none; background: transparent; } QPushButton:hover { font-size: 10px; }")
        btn.clicked.connect(partial(self.remove_item_safe, item))
        layout.addWidget(lbl)
        layout.addStretch()
        layout.addWidget(btn)
        item.setSizeHint(widget.sizeHint())
        self.setItemWidget(item, widget)
    def remove_item_safe(self, item):
        row = self.row(item)
        widget = self.itemWidget(item)
        if widget:
            widget.deleteLater() 
        self.takeItem(row)
class SmartPreChecker:
    """智能预检逻辑"""
    
    BPP_VERY_LOW = 0.005
    BPP_HEVC_HIGH = 0.2
    BPP_VERY_HIGH = 0.3
    MIN_DURATION_FOR_CHECK = 30
    MIN_DURATION_FOR_SAMPLE = 60
    SAMPLE_CLIP_DURATION = 15
    SAMPLE_CLIP_MULTI = 3
    SAMPLE_CLIP_SINGLE = 10
    RACE_CLIP_DURATION = 15
    RACE_TIMEOUT_CPU = 60
    RACE_TIMEOUT_GPU = 30
    LOW_BITRATE_THRESHOLD = 2000
    HIGH_BITRATE_THRESHOLD = 4000
    
    def __init__(self, config, input_file, output_file, cancel_check=None):
        self.config = config
        self.input_file = input_file
        self.output_file = output_file
        self.temp_files = []
        self.cancel_check = cancel_check 
    def _run_wait(self, cmd, timeout=None):
        """执行命令并支持毫秒级中断"""
        if self.cancel_check and self.cancel_check(): raise InterruptedError("用户终止")
        startupinfo, creationflags = get_subprocess_flags()
        p = subprocess.Popen(cmd, startupinfo=startupinfo, creationflags=creationflags)
        start_t = time.time()
        while p.poll() is None:
            if self.cancel_check and self.cancel_check():
                p.kill()
                raise InterruptedError("用户终止")
            if timeout and (time.time() - start_t > timeout):
                p.kill()
                raise subprocess.TimeoutExpired(cmd, timeout)
            time.sleep(0.1) 
        return p.returncode
    def get_video_info(self, path):
        try:
            startupinfo, creationflags = get_subprocess_flags()
            cmd = [get_bin("ffprobe"), "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path]
            res = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=10, startupinfo=startupinfo, creationflags=creationflags)
            data = json.loads(res.stdout)
            v_stream = next((s for s in data.get('streams', []) if s.get('codec_type') == 'video'), None)
            fmt = data.get('format', {})
            if not v_stream: return None
            fps_val = 30.0
            try:
                fps_str = v_stream.get('r_frame_rate', '30/1')
                num, den = map(int, fps_str.split('/'))
                if den != 0: fps_val = num / den
            except (ValueError, ZeroDivisionError):
                pass
            bitrate = int(fmt.get('bit_rate', v_stream.get('bit_rate', 0)))
            if bitrate == 0:
                duration = float(fmt.get('duration', 0))
                if duration > 0:
                    bitrate = (os.path.getsize(path) * 8) / duration
            return {
                "width": int(v_stream.get('width', 1920)),
                "height": int(v_stream.get('height', 1080)),
                "duration": float(fmt.get('duration', 0)),
                "bitrate": bitrate / 1000,
                "fps": fps_val,
                "codec": v_stream.get('codec_name', 'unknown')
            }
        except (json.JSONDecodeError, subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return None
    def find_best_encoder(self, log_callback):
        """
        全能赛马模式：公平竞争版
        优化1：所有选手统一使用【等效平衡速度】(CPU-Medium/6 vs GPU-Medium/P4)，确保同台竞技公平性
        优化2：BPP熔断机制，防止过度压缩
        """
        info = self.get_video_info(self.input_file)
        if not info or info['duration'] < self.MIN_DURATION_FOR_CHECK: return None
        pixel_count = info['width'] * info['height']
        bpp = (info['bitrate'] * 1000) / (pixel_count * info['fps']) if pixel_count > 0 and info['fps'] > 0 else 0
        if bpp < self.BPP_VERY_LOW: 
             log_callback(f"⏹ 源视频码率极低 (BPP:{bpp:.4f})，跳过优选模式", "warning")
             return None
        start_ts = info['duration'] / 2
        src_clip_handle, src_clip = tempfile.mkstemp(suffix=".mp4")
        os.close(src_clip_handle)
        self.temp_files.append(src_clip)
        cut_cmd = [get_bin("ffmpeg"), "-y", "-ss", str(start_ts), "-i", self.input_file,
                   "-t", str(self.RACE_CLIP_DURATION), "-c", "copy", "-map", "0:v:0?", "-map", "0:a:0?",
                   "-avoid_negative_ts", "1", "-loglevel", "error", src_clip]
        try: self._run_wait(cut_cmd, timeout=30)
        except InterruptedError:
            raise
        except Exception:
            return None
        if not os.path.exists(src_clip) or os.path.getsize(src_clip) < 1024: return None
        try: user_crf = int(self.config.get('crf', 28))
        except (ValueError, TypeError): user_crf = 28
        def get_crf(offset): return str(max(0, min(63, user_crf + offset)))
        candidates = []
        hw_support = self.config.get('hw_support', {})
        candidates.append({'hw_idx': 0, 'codec_idx': 0, 'preset': '6', 'crf': get_crf(4), 'name': 'CPU-SVT-AV1'})
        candidates.append({'hw_idx': 0, 'codec_idx': 1, 'preset': 'medium', 'crf': get_crf(0), 'name': 'CPU-x265'})
        candidates.append({'hw_idx': 0, 'codec_idx': 2, 'preset': 'medium', 'crf': get_crf(-5), 'name': 'CPU-x264'})
        gpu_candidates = []
        if hw_support.get('nvidia', {}).get('found'):
            gpu_candidates.append({'hw_idx': 1, 'codec_idx': 1, 'preset': 'p4', 'crf': get_crf(0), 'name': 'NVIDIA-HEVC'})
            if hw_support['nvidia'].get('av1_enc'):
                gpu_candidates.append({'hw_idx': 1, 'codec_idx': 3, 'preset': 'p4', 'crf': get_crf(4), 'name': 'NVIDIA-AV1'})
        elif hw_support.get('intel', {}).get('found'):
            gpu_candidates.append({'hw_idx': 2, 'codec_idx': 1, 'preset': 'medium', 'crf': get_crf(0), 'name': 'Intel-HEVC'})
            if hw_support['intel'].get('av1_enc'):
                gpu_candidates.append({'hw_idx': 2, 'codec_idx': 3, 'preset': 'medium', 'crf': get_crf(4), 'name': 'Intel-AV1'})
        elif hw_support.get('amd', {}).get('found'):
            gpu_candidates.append({'hw_idx': 3, 'codec_idx': 1, 'preset': 'balanced', 'crf': get_crf(0), 'name': 'AMD-HEVC'})
            if hw_support['amd'].get('av1_enc'):
                gpu_candidates.append({'hw_idx': 3, 'codec_idx': 3, 'preset': 'balanced', 'crf': get_crf(4), 'name': 'AMD-AV1'})
        candidates.extend(gpu_candidates)
        best_result = None
        min_size = float('inf')
        original_config = self.config.copy()
        log_callback(f"🏁 优选启动 (基准CRF:{user_crf} | 模式:Balance): {len(candidates)} 位选手...", "info")
        for cand in candidates:
            dst_clip_handle, dst_clip = tempfile.mkstemp(suffix=".mp4")
            os.close(dst_clip_handle)
            self.temp_files.append(dst_clip)
            self.config.update(cand)
            self.config['is_2pass'] = False
            cmds = self.build_test_command(src_clip, dst_clip, cand['preset'])
            if not cmds: continue
            cmd = cmds[0] + ["-loglevel", "error"]
            start_t = time.time()
            try:
                timeout = self.RACE_TIMEOUT_CPU if cand['hw_idx'] == 0 else self.RACE_TIMEOUT_GPU
                self._run_wait(cmd, timeout=timeout)
            except subprocess.TimeoutExpired:
                log_callback(f"❌ [{cand['name']}] 超时退赛", "warning")
                continue
            except InterruptedError: raise 
            if os.path.exists(dst_clip) and os.path.getsize(dst_clip) > 0:
                size = os.path.getsize(dst_clip)
                cost = time.time() - start_t
                size_kb = size / 1024
                is_best = ""
                if size < min_size:
                    if min_size != float('inf'): is_best = "⭐暂列第一"
                    min_size = size
                    best_result = cand
                log_callback(f"🏃 [{cand['name']}] 成绩: {size_kb:.1f}KB (耗时{cost:.1f}s) {is_best}", "info")
            else:
                log_callback(f"❌ [{cand['name']}] 运行失败", "warning")
        self.config = original_config
        return best_result
    
    def _generate_timestamps(self, duration, num_clips):
        if num_clips == 1:
            return [duration / 3]
        return [duration * (i + 1) / (num_clips + 1) for i in range(num_clips)]
    
    def _sample_single_point(self, timestamp, clip_duration, preset):
        src_clip_handle, src_clip = tempfile.mkstemp(suffix=".mp4")
        os.close(src_clip_handle)
        dst_clip_handle, dst_clip = tempfile.mkstemp(suffix=".mp4")
        os.close(dst_clip_handle)
        self.temp_files.extend([src_clip, dst_clip])
        
        cut_cmd = [get_bin("ffmpeg"), "-y", "-ss", str(timestamp), "-i", self.input_file,
                   "-t", str(clip_duration), "-c", "copy", "-map", "0:v:0?", "-map", "0:a:0?",
                   "-avoid_negative_ts", "1", "-loglevel", "error", src_clip]
        try:
            self._run_wait(cut_cmd, timeout=20)
        except InterruptedError:
            raise
        except subprocess.TimeoutExpired:
            return None, None
        
        if not os.path.exists(src_clip) or os.path.getsize(src_clip) < 1024:
            return None, None
        
        compress_cmds = self.build_test_command(src_clip, dst_clip, preset)
        if not compress_cmds:
            return None, None
        
        compress_cmd = compress_cmds[0]
        compress_cmd.extend(["-loglevel", "error"])
        try:
            self._run_wait(compress_cmd, timeout=60)
        except InterruptedError:
            raise
        except subprocess.TimeoutExpired:
            return None, None
        
        if not os.path.exists(dst_clip) or os.path.getsize(dst_clip) == 0:
            return None, None
        
        return os.path.getsize(src_clip), os.path.getsize(dst_clip)
    
    def run_sampling(self, info, mode="multi"):
        duration = info.get('duration', 0)
        if duration < self.MIN_DURATION_FOR_SAMPLE:
            return True, 1.0, f"时长<{self.MIN_DURATION_FOR_SAMPLE}s，采样意义不大"
        real_preset = self.config.get('preset', 'medium')
        presets = {
            "multi": (real_preset, self.SAMPLE_CLIP_SINGLE, self.SAMPLE_CLIP_MULTI),
            "single": (real_preset, self.SAMPLE_CLIP_SINGLE, 1)
        }
        preset, clip_duration, num_clips = presets[mode]
        if duration < (clip_duration * num_clips + 30):
            num_clips = 1
            clip_duration = min(10, int(duration / 4))
            if clip_duration < 2: return True, 1.0, "可采样时长过短"
        
        timestamps = self._generate_timestamps(duration, num_clips)
        total_src_size, total_dst_size = 0, 0
        
        for ts in timestamps:
            try:
                src_size, dst_size = self._sample_single_point(ts, clip_duration, preset)
                if src_size and dst_size:
                    total_src_size += src_size
                    total_dst_size += dst_size
            except InterruptedError:
                raise
        if total_src_size == 0:
            return True, 1.0, "采样失败，默认执行"
        ratio = total_dst_size / total_src_size
        msg_prefix = "极速" if mode == "multi" else "深度"
        if mode == "multi":
            if ratio < 0.85: return True, ratio, f"{msg_prefix}采样压缩比 {ratio:.2f}， 体积显著变小"
            if ratio > 1.05: return False, ratio, f"{msg_prefix}采样压缩比 {ratio:.2f}，可能体积变大"
            return None, ratio, "收益不明确"
        else:
            if ratio < 0.98: return True, ratio, f"{msg_prefix}采样压缩比 {ratio:.2f}，体积存在变小可能"
            else: return False, ratio, f"{msg_prefix}采样压缩比 {ratio:.2f}，确认变大或无变化"
    def check(self, log_callback):
        try:
            info = self.get_video_info(self.input_file)
            if not info: return True, "无法获取元数据，强制执行", None
            if info['duration'] <= 0: return True, "时长信息无效，强制执行", None
            if info['duration'] < 30: return True, "时长<30s，直接处理", None
            codec_idx = self.config.get('codec_idx', 0)
            target_codecs = ["av1", "hevc", "h264", "av1", "copy"]
            target_name = target_codecs[codec_idx]
            if target_name == "copy": return True, "复制模式不预检", None
            pixel_count = info['width'] * info['height']
            bpp = (info['bitrate'] * 1000) / (pixel_count * info['fps']) if pixel_count > 0 and info['fps'] > 0 else 0
            is_hevc_src = info['codec'] in ['hevc', 'h265']
            if bpp > self.BPP_VERY_HIGH or (is_hevc_src and bpp > self.BPP_HEVC_HIGH):
                return True, f"L1: BPP({bpp:.4f})极高，判定为源片", None
            codec_rank = {'h264': 1, 'hevc': 2, 'h265': 2, 'av1': 3}
            src_rank = codec_rank.get(info['codec'], 0)
            target_rank = codec_rank.get(target_name, 0)
            if target_rank > src_rank and info['bitrate'] > self.HIGH_BITRATE_THRESHOLD:
                log_callback(f"L1: 编码器有代差优势({target_name}>{info['codec']})且源码率高({int(info['bitrate'])}k)，建议压缩，进入采样验证", "info")
            elif bpp < self.BPP_VERY_LOW: 
                return False, f"L1: BPP({bpp:.4f})低且编码器无代差优势", None
            if info['codec'] == target_name and info['bitrate'] < self.LOW_BITRATE_THRESHOLD:
                return False, f"L1: 编码一致且码率低({int(info['bitrate'])}k)", None
            log_callback("L1通过，进入L2多点极速采样...", "info")
            l2_pass, l2_ratio, l2_msg = self.run_sampling(info, mode="multi")
            
            # 生成预估信息（新增功能）
            estimate_info = None
            if l2_ratio is not None and l2_ratio < 1.0:
                src_size = os.path.getsize(self.input_file)
                estimated_size = src_size * l2_ratio
                saved_size = src_size - estimated_size
                estimate_info = f"预估输出: {self.format_size(estimated_size)} | 预计减重: {self.format_size(saved_size)} ({(1-l2_ratio)*100:.1f}%)"
            
            if l2_pass is not None:
                return l2_pass, f"L2: {l2_msg}", estimate_info
            log_callback(f"L2收益不明(比率:{l2_ratio:.2f})，进入L3深度验证...", "info")
            l3_pass, l3_ratio, l3_msg = self.run_sampling(info, mode="single")
            
            # 更新预估信息
            if l3_ratio is not None and l3_ratio < 1.0:
                src_size = os.path.getsize(self.input_file)
                estimated_size = src_size * l3_ratio
                saved_size = src_size - estimated_size
                estimate_info = f"预估输出: {self.format_size(estimated_size)} | 预计减重: {self.format_size(saved_size)} ({(1-l3_ratio)*100:.1f}%)"
            
            return l3_pass, f"L3: {l3_msg}", estimate_info
        except InterruptedError:
            raise
        except Exception as e:
            log_callback(f"预检异常: {traceback.format_exc()}", "error")
            return True, f"预检异常，强制执行: {str(e)}", None
        finally:
            self.cleanup_temp()
    
    def format_size(self, size):
        return format_size(size)
    def build_test_command(self, input_file, output_file, preset):
        cfg = self.config
        hw_idx = cfg['hw_idx']
        codec_idx = cfg['codec_idx']
        is_2pass = cfg['is_2pass']
        crf = cfg['crf']
        bitrate = cfg['bitrate']
        try:
            v_codec = CompressWorker.ENCODERS[codec_idx][hw_idx]
        except IndexError:
            v_codec = CompressWorker.ENCODERS[codec_idx][0]
        if codec_idx == 0:
            v_codec = "libsvtav1"
            hw_idx = 0
        cmd = [get_bin("ffmpeg"), "-y", "-i", input_file, "-c:v", v_codec]
        if is_2pass:
            cmd.extend(["-b:v", f"{bitrate}k"])
        else:
            if hw_idx == 1: 
                cmd.extend(["-rc", "vbr", "-cq", crf])
                cmd.extend(["-preset", "p7"])
                cmd.extend(["-rc-lookahead", "20"])
            elif hw_idx == 0: 
                cmd.extend(["-crf", crf, "-preset", preset])
                if "svtav1" in v_codec:
                    cmd.extend(["-pix_fmt", "yuv420p10le", "-svtav1-params", "film-grain=8"])
            else: 
                cmd.extend(["-global_quality", crf, "-preset", "medium"])
        cmd.extend(["-c:a", "copy", output_file])
        return [cmd]
    def cleanup_temp(self):
        cleanup_temp_files(self.temp_files)
class CompressWorker(QThread):
    log_signal = pyqtSignal(str, str)
    progress_signal = pyqtSignal(int)
    finished_signal = pyqtSignal(bool)
    status_signal = pyqtSignal(str)
    settings_changed_signal = pyqtSignal(dict)
    estimate_signal = pyqtSignal(str)
    
    DURATION_RE = re.compile(r"Duration: (\d{2}):(\d{2}):(\d{2}).(\d{2})")
    TIME_RE = re.compile(r"time=(\d{2}):(\d{2}):(\d{2}).(\d{2})")
    DISK_SPACE_BUFFER_RATIO = 1.5
    FALLBACK_SIZE_RATIO = 0.7
    
    ENCODERS = {
        0: ["libsvtav1"],
        1: ["libx265", "hevc_nvenc", "hevc_qsv", "hevc_amf"],
        2: ["libx264", "h264_nvenc", "h264_qsv", "h264_amf"],
        3: ["libsvtav1", "av1_nvenc", "av1_qsv", "av1_amf"],
        4: ["copy"]
    }
    def __init__(self, input_file, output_file, config, smart_check=True, force_mode=False, task_suffix=""):
        super().__init__()
        self.input_file = input_file
        self.output_file = output_file
        self.config = config
        self.smart_check = smart_check
        self.force_mode = force_mode
        self.task_suffix = task_suffix
        self.process = None
        self.is_cancelled = False
        self.temp_files = []
        self.total_duration = 0
        self.current_pass = 0
        self.total_passes = 1
        self.start_time = 0
        self.use_fallback_progress = False
    def run(self):
        try:
            # 检查磁盘空间
            try:
                output_dir = os.path.dirname(self.output_file) or '.'
                free_space = shutil.disk_usage(output_dir).free
                input_size = os.path.getsize(self.input_file)
                estimated_need = input_size * self.DISK_SPACE_BUFFER_RATIO
                if free_space < estimated_need:
                    raise Exception(f"磁盘空间不足！需要至少 {estimated_need/1024/1024/1024:.2f}GB，当前剩余 {free_space/1024/1024/1024:.2f}GB")
            except Exception as e:
                if "磁盘空间不足" in str(e):
                    self.log_signal.emit(str(e), "error")
                    self.finished_signal.emit(False)
                    return
            
            if self.config.get('auto_best', False):
                self.status_signal.emit(f"正在优选最佳编码: {os.path.basename(self.input_file)}")
                racer = SmartPreChecker(self.config, self.input_file, self.output_file, lambda: self.is_cancelled)
                best_settings = racer.find_best_encoder(self.log_wrapper)
                racer.cleanup_temp()
                if self.is_cancelled: return
                if best_settings:
                    self.config.update(best_settings)
                    self.config['is_2pass'] = False 
                    self.settings_changed_signal.emit(self.config) 
                    self.log_signal.emit(f"🏆 优选胜出: {best_settings['name']} (已自动应用)", "summary")
                else:
                    self.log_signal.emit("优选无显著差异或失败，保持默认设置", "warning")
            if self.smart_check:
                self.status_signal.emit(f"智能预检: {os.path.basename(self.input_file)}{self.task_suffix}")
                checker = SmartPreChecker(self.config, self.input_file, self.output_file, lambda: self.is_cancelled)
                should_run, reason, estimate_info = checker.check(self.log_wrapper)
                if self.is_cancelled: return
                
                # 显示预估信息（新增功能）
                if estimate_info:
                    self.estimate_signal.emit(estimate_info)
                    self.log_signal.emit(f"📊 {estimate_info}", "info")
                
                if not should_run:
                    if self.force_mode:
                        self.log_signal.emit(f"⚠ 强制执行: 已忽略预检拦截 [{reason}]", "warning")
                    else:
                        self.log_signal.emit(f"跳过: {reason}", "warning")
                        self.finished_signal.emit(True)
                        return
                self.log_signal.emit(f"通过: {reason}", "info")
            self.status_signal.emit(f"正在压缩: {os.path.basename(self.input_file)}{self.task_suffix}")
            if self.is_cancelled: return
            cmds = self.build_ffmpeg_commands(preview=False)
            self.total_passes = len(cmds)
            start_time = time.time()
            self.start_time = start_time
            for i, cmd in enumerate(cmds):
                self.current_pass = i + 1
                if self.is_cancelled: break
                pass_info = f" (Pass {self.current_pass}/{self.total_passes})" if self.total_passes > 1 else ""
                self.status_signal.emit(f"正在压缩: {os.path.basename(self.input_file)}{self.task_suffix}")
                self.log_signal.emit(f"执行压缩{pass_info}...", "info")
                self.process = QProcess()
                self.process.setProcessChannelMode(QProcess.MergedChannels)
                self.process.readyReadStandardOutput.connect(self.handle_process_output)
                self.process.start(cmd[0], cmd[1:])
                if not self.process.waitForStarted(10000):
                    raise Exception(f"启动FFmpeg失败: {self.process.errorString()}")
                while self.process.state() == QProcess.Running:
                    if self.is_cancelled:
                        self.process.terminate()
                        if not self.process.waitForFinished(2000):
                            self.process.kill()
                        self.log_signal.emit("操作已取消", "warning")
                        self.finished_signal.emit(False)
                        return
                    if self.use_fallback_progress:
                        self.update_fallback_progress()
                    self.process.waitForFinished(100)
                if self.process.exitStatus() != QProcess.NormalExit or self.process.exitCode() != 0:
                    err_code = self.process.exitCode()
                    err_msg = f"FFmpeg异常退出 代码: {err_code}"
                    if err_code == -1313558101 or err_code == 1:
                        hw_map = {1: "NVIDIA", 2: "Intel", 3: "AMD"}
                        hw_name = hw_map.get(self.config.get('hw_idx'), "当前硬件")
                        err_msg += f" ({hw_name}硬件编码器初始化失败，请改用CPU或其他硬件加速。)"
                    elif err_code == -1073741515 or err_code == -1073741790:
                        err_msg += " (依赖库缺失或版本不兼容，请检查FFmpeg组件是否完整或被杀毒软件误删)"
                    raise Exception(err_msg)
            if not self.is_cancelled:
                if os.path.exists(self.output_file):
                    # 输出文件校验（新增功能）
                    verify_ok, verify_msg = self.verify_output()
                    if not verify_ok:
                        self.log_signal.emit(f"⚠ 校验警告: {verify_msg}", "warning")
                    else:
                        self.log_signal.emit(f"✓ 校验通过: {verify_msg}", "info")
                    
                    src_size = os.path.getsize(self.input_file)
                    dst_size = os.path.getsize(self.output_file)
                    diff = src_size - dst_size
                    ratio = (diff / src_size) * 100 if src_size > 0 else 0
                    duration = time.time() - start_time
                    summary = (f"✔ 完成 | 耗时: {int(duration)}s | "
                               f"{self.format_size(src_size)} -> {self.format_size(dst_size)} | "
                               f"减重: {self.format_size(diff)} ({ratio:.2f}%)")
                    self.log_signal.emit(summary, "summary")
                    self.progress_signal.emit(100)
                    self.finished_signal.emit(True)
                else:
                    raise Exception("输出文件未生成")
        except Exception as e:
            if "用户终止" in str(e):
                 self.log_signal.emit("⏹ 操作已停止", "warning")
            else:
                 self.log_signal.emit(f"错误: {str(e)}", "error")
            self.finished_signal.emit(False)
        finally:
            self.cleanup_temp()
    def log_wrapper(self, msg, level):
        self.log_signal.emit(msg, level)
    
    def verify_output(self):
        """校验输出文件完整性（新增功能）"""
        try:
            checker = SmartPreChecker(self.config, self.input_file, self.output_file)
            in_info = checker.get_video_info(self.input_file)
            out_info = checker.get_video_info(self.output_file)
            
            if not out_info:
                return False, "输出文件无法读取或已损坏"
            
            if not in_info:
                return True, "源文件元数据缺失，跳过校验"
            
            # 检查时长差异
            duration_diff = abs(in_info.get('duration', 0) - out_info.get('duration', 0))
            if duration_diff > 2.0:  # 允许2秒误差
                return False, f"时长不一致（差异{duration_diff:.1f}秒）"
            
            # 检查分辨率
            if in_info.get('width') != out_info.get('width') or in_info.get('height') != out_info.get('height'):
                # 如果用户设置了缩放，则不报错
                if self.config.get('res_idx', 0) == 0:
                    return False, f"分辨率异常变化"
            
            return True, "时长和分辨率一致"
        except Exception as e:
            return True, f"校验异常，跳过: {str(e)}"
    
    def build_ffmpeg_commands(self, preview=False):
        cfg = self.config
        hw_idx = cfg['hw_idx']
        codec_idx = cfg['codec_idx']
        is_2pass = cfg['is_2pass']
        crf = cfg['crf']
        bitrate = cfg['bitrate']
        preset = cfg['preset']
        res_idx = cfg['res_idx']
        acodec_idx = cfg['acodec_idx']
        abitrate = cfg['abitrate']
        base = [get_bin("ffmpeg"), "-y", "-i", self.input_file]
        is_audio_only = self.output_file.lower().endswith(('.mp3', '.wav', '.flac', '.m4a'))
        try:
            v_codec = self.ENCODERS[codec_idx][hw_idx] if codec_idx != 4 else "copy"
        except IndexError:
            v_codec = self.ENCODERS[codec_idx][0]
        if codec_idx == 0:
            v_codec = "libsvtav1"
            hw_idx = 0
        cmd = list(base)
        if not is_audio_only:
            cmd.extend(["-map", "0:v:0?", "-map", "0:a:0?"])
            cmd.extend(["-c:v", v_codec])
            if v_codec != "copy":
                if res_idx == 1: cmd.extend(["-vf", "scale=1920:-2"])
                elif res_idx == 2: cmd.extend(["-vf", "scale=1280:-2"])
                elif res_idx == 3: cmd.extend(["-vf", "scale=720:-2"])
            if is_2pass:
                cmd.extend(["-b:v", f"{bitrate}k"])
            else:
                if hw_idx == 1:
                    if "hevc" in v_codec:
                        cmd.extend(["-pix_fmt", "p010le", "-profile:v", "main10"])
                    cmd.extend(["-rc", "vbr", "-cq", crf, "-preset", preset, "-multipass", "qres"])
                    cmd.extend(["-rc-lookahead", "32"])
                    cmd.extend(["-spatial_aq", "1", "-temporal_aq", "1"])
                    cmd.extend(["-bf", "4"])
                    cmd.extend(["-b_ref_mode", "each"])
                    cmd.extend(["-g", "300", "-keyint_min", "30"])
                elif hw_idx == 0:
                    if "svtav1" in v_codec:
                        cmd.extend(["-crf", crf, "-preset", preset])
                        cmd.extend(["-pix_fmt", "yuv420p10le", "-svtav1-params", "film-grain=8"])
                    else:
                        cmd.extend(["-crf", crf, "-preset", preset])
                        if "libx264" in v_codec: cmd.extend(["-tune", "film"])
                        if "libx265" in v_codec: cmd.extend(["-x265-params", "aq-mode=3:log-level=error"])
                elif hw_idx == 2:
                    cmd.extend(["-global_quality", crf, "-preset", preset])
                elif hw_idx == 3:
                    cmd.extend(["-quality", preset, "-rc", "vbr_latency"])
        else:
            cmd.append("-vn")
        if self.output_file.endswith(".mp3"):
            cmd.extend(["-c:a", "libmp3lame", "-b:a", f"{abitrate}k", "-ar", "44100"])
        else:
            if acodec_idx == 0: cmd.extend(["-c:a", "aac", "-b:a", f"{abitrate}k", "-ar", "44100"])
            elif acodec_idx == 1: cmd.extend(["-c:a", "libmp3lame", "-b:a", f"{abitrate}k", "-ar", "44100"])
            elif acodec_idx == 2: cmd.extend(["-c:a", "copy"])
            elif acodec_idx == 3: cmd.append("-an")
        if is_2pass and not is_audio_only:
            if preview:
                log_prefix = "temp_passlog"
                null_dev = "NUL" if sys.platform == "win32" else "/dev/null"
            else:
                log_handle, log_prefix_base = tempfile.mkstemp()
                os.close(log_handle)
                log_prefix = f"{log_prefix_base}_passlog"
                log_file1 = f"{log_prefix}-0.log"
                log_file2 = f"{log_prefix}-0.log.mbtree" 
                self.temp_files.extend([log_prefix_base, log_file1, log_file2])
                null_dev = "NUL" if sys.platform == "win32" else "/dev/null"
            cmd1 = list(cmd) + ["-pass", "1", "-passlogfile", log_prefix, "-f", "null", null_dev]
            if "-c:a" in cmd1:
                idx = cmd1.index("-c:a")
                if idx + 1 < len(cmd1):
                    cmd1.pop(idx+1)
                cmd1[idx] = "-an"
            cmd2 = list(cmd) + ["-pass", "2", "-passlogfile", log_prefix, self.output_file]
            return [cmd1, cmd2]
        else:
            cmd.append(self.output_file)
            return [cmd]
    def handle_process_output(self):
        try:
            data = self.process.readAllStandardOutput()
            text = bytes(data).decode('utf-8', errors='ignore').strip()
            if not text: return
            text = re.sub(r"size=\s*(\d+)KiB", lambda m: f"size= {int(m.group(1))/1024:.1f}MB", text)
            self.log_signal.emit(text, "info")
            if "Duration:" in text:
                m = self.DURATION_RE.search(text)
                if m:
                    h, m_val, s, ms = map(int, m.groups())
                    self.total_duration = h * 3600 + m_val * 60 + s + ms / 100
            
            if self.total_duration > 0 and "time=" in text:
                m = self.TIME_RE.search(text)
                if m:
                    h, m_val, s, ms = map(int, m.groups())
                    cur_time = h * 3600 + m_val * 60 + s + ms / 100
                    pct = min(int((cur_time / self.total_duration) * 100), 100)
                    base = ((self.current_pass - 1) / self.total_passes) * 100
                    chunk = (1 / self.total_passes) * 100
                    final_pct = int(base + (pct / 100 * chunk))
                    self.progress_signal.emit(final_pct)
            elif self.total_duration == 0 and self.start_time > 0:
                self.use_fallback_progress = True
        except Exception:
            pass
    
    def update_fallback_progress(self):
        if not self.use_fallback_progress or not os.path.exists(self.output_file):
            return
        try:
            input_size = os.path.getsize(self.input_file)
            current_size = os.path.getsize(self.output_file)
            elapsed = time.time() - self.start_time
            if elapsed > 5 and current_size > 0:
                estimated_total_size = input_size * self.FALLBACK_SIZE_RATIO
                pct = min(int((current_size / estimated_total_size) * 100), 99)
                base = ((self.current_pass - 1) / self.total_passes) * 100
                chunk = (1 / self.total_passes) * 100
                final_pct = int(base + (pct / 100 * chunk))
                self.progress_signal.emit(min(final_pct, 99))
        except Exception:
            pass
    def cleanup_temp(self):
        cleanup_temp_files(self.temp_files)
        if self.process and self.process.state() == QProcess.Running:
            self.process.terminate()
            if not self.process.waitForFinished(2000):
                self.process.kill()
    def format_size(self, size):
        return format_size(size)
    def stop(self):
        """优雅终止进程，先SIGTERM后SIGKILL"""
        self.is_cancelled = True
        if self.process and self.process.state() == QProcess.Running:
            self.process.terminate()  # 发送终止信号
            if not self.process.waitForFinished(3000):  # 等待3秒
                self.process.kill()  # 强制杀死
                self.process.waitForFinished(1000)
class MainWindow(QMainWindow):
    HW_CACHE_EXPIRE_SECONDS = 86400
    DISK_SPACE_BUFFER_RATIO = 1.5
    TASK_DELAY_MS = 500
    
    def __init__(self):
        super().__init__()
        self.worker = None
        self.is_batch_mode = False
        self.batch_queue = []
        self.current_batch_index = 0
        self.hue_value = 0
        self.base_size = (600, 700)
        self._really_quit = False
        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self.update_label_color)
        self.preview_update_timer = QTimer(self)  # 新增：命令预览防抖定时器
        self.preview_update_timer.setSingleShot(True)
        self.preview_update_timer.timeout.connect(self._do_update_command_preview)
        QApplication.setStyle(FastToolTipStyle(QApplication.style()))
        self.init_ui()
        self.check_ffmpeg_availability() 
        self.load_settings()
        self.probe_and_setup_hardware_options()
        self.update_command_preview()
        self.apply_styles(1.0)
        self.setup_tray()
    def check_ffmpeg_availability(self):
        """优化：启动时检查FFmpeg是否存在"""
        path = get_bin("ffmpeg")
        startupinfo, creationflags = get_subprocess_flags()
        try:
            subprocess.run([path, "-version"], capture_output=True, startupinfo=startupinfo, creationflags=creationflags)
        except FileNotFoundError:
            QMessageBox.critical(self, "错误", "未找到 ffmpeg 可执行文件。\n请确保 ffmpeg 与程序在同一目录或在系统 PATH 中。")
            self.btn_run.setEnabled(False)
    def init_ui(self):
        self.setWindowTitle("视频极致压缩 by Fish")
        self.resize(*self.base_size)
        self.setMinimumSize(420, 550)
        icon_path = "app.ico"
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        else:
            self.setWindowIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)
        self.main_layout.setSpacing(10)
        self.main_layout.setContentsMargins(15, 15, 15, 15)
        self.list_b = BatchListWidget()
        self.chk_auto_best = QCheckBox("体积优选")
        self.chk_auto_best.setToolTip("勾选后，程序会先测试不同编码器(AV1/HEVC/CPU/GPU)，\n自动选择体积最小的方案进行压缩。\n注意：这会增加几十秒的启动耗时。")
        self.chk_smart = QCheckBox("智能预检")
        self.chk_force = QCheckBox("强制执行")
        self.chk_sd = QCheckBox("完成关机")
        self.list_b.model().rowsInserted.connect(self.on_list_changed)
        self.list_b.model().rowsRemoved.connect(self.on_list_changed)
        file_group = QGroupBox("文件选项")
        file_layout = QGridLayout(file_group)
        file_layout.setSpacing(10)
        lbl_input_files = QLabel("视频文件：")
        btn_add_files = QPushButton("添加")
        btn_add_files.setObjectName("btn_cyan")
        btn_add_files.clicked.connect(self.add_batch)
        btn_clear_list = QPushButton("清空")
        btn_clear_list.setObjectName("btn_red")
        btn_clear_list.clicked.connect(self.list_b.clear)
        lbl_output = QLabel("输出路径：")
        self.out_edit = DropLineEdit()
        self.out_edit.setPlaceholderText("添加单个文件后可自定义输出路径...")
        self.out_edit.textChanged.connect(self.update_command_preview)
        self.out_edit.setEnabled(False)
        btn_output = QPushButton("保存")
        btn_output.setObjectName("btn_orange")
        btn_output.clicked.connect(self.sel_out)
        file_layout.addWidget(lbl_input_files, 0, 0, 2, 1, Qt.AlignVCenter)
        file_layout.addWidget(self.list_b, 0, 1, 2, 1)
        file_layout.addWidget(btn_add_files, 0, 2)
        file_layout.addWidget(btn_clear_list, 1, 2, Qt.AlignTop)
        file_layout.addWidget(lbl_output, 3, 0)
        file_layout.addWidget(self.out_edit, 3, 1)
        file_layout.addWidget(btn_output, 3, 2)
        checkbox_layout = QHBoxLayout()
        checkbox_layout.addStretch(1)
        checkbox_layout.addWidget(self.chk_auto_best)
        checkbox_layout.addWidget(self.chk_smart)
        checkbox_layout.addWidget(self.chk_force)
        checkbox_layout.addWidget(self.chk_sd)
        file_layout.addLayout(checkbox_layout, 4, 1)
        self.main_layout.addWidget(file_group)
        settings_group = QGroupBox("参数设置")
        settings_layout = QGridLayout(settings_group)
        settings_layout.setVerticalSpacing(10)
        settings_layout.setHorizontalSpacing(20)
        settings_layout.setContentsMargins(15, 15, 15, 15)
        def create_setting_widget(label_text, widget):
            container = QWidget()
            layout = QHBoxLayout(container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            label = QLabel(label_text)
            layout.addWidget(label)
            layout.addWidget(widget)
            layout.setStretch(1, 1)
            return container
        self.c_fmt = QComboBox()
        self.c_fmt.addItems(["MP4", "MKV", "AVI", "MOV", "MP3", "WAV"])
        self.c_fmt.setItemData(0, "通用性最强，兼容所有设备和网页 (推荐)", Qt.ToolTipRole)
        self.c_fmt.setItemData(1, "支持多音轨/软字幕，封装能力强", Qt.ToolTipRole)
        self.c_fmt.setItemData(2, "老旧格式，体积大，兼容性一般", Qt.ToolTipRole)
        self.c_fmt.setItemData(3, "苹果设备友好，剪辑软件偏好格式", Qt.ToolTipRole)
        self.c_fmt.setItemData(4, "纯音频，广泛支持，体积小", Qt.ToolTipRole)
        self.c_fmt.setItemData(5, "纯音频，无损音质，体积大", Qt.ToolTipRole)
        self.c_fmt.currentIndexChanged.connect(self.update_ui_logic)
        self.c_hw = QComboBox()
        self.c_hw.addItems(["CPU", "NVIDIA", "Intel", "AMD"])
        self.c_hw.setToolTip("选择硬件加速设备 (需对应显卡支持)")
        self.c_codec = QComboBox()
        self.c_codec.addItem("SVT-AV1", 0)
        self.c_codec.addItem("H.265", 1)
        self.c_codec.addItem("H.264", 2)
        self.c_codec.addItem("AV1", 3)
        self.c_codec.addItem("Copy", 4)
        self.c_codec.setItemData(0, "CPU软解AV1，高压缩率，画质优但速度较慢", Qt.ToolTipRole)
        self.c_codec.setItemData(1, "HEVC高效编码，体积比H.264小约50% (推荐)", Qt.ToolTipRole)
        self.c_codec.setItemData(2, "AVC通用编码，兼容性之王，所有设备均可播放", Qt.ToolTipRole)
        self.c_codec.setItemData(3, "标准AV1，开源免专利费，未来主流", Qt.ToolTipRole)
        self.c_codec.setItemData(4, "直接复制视频流，不重新编码，极速", Qt.ToolTipRole)
        self.c_codec.setCurrentIndex(1)
        self.c_preset = QComboBox()
        self.c_preset.setToolTip("预设速度：越慢画质越好体积越小，越快则反之")
        self.c_res = QComboBox()
        self.c_res.addItems(["保持原样", "1920x1080 (1080p)", "1280x720 (720p)", "720x480 (480p)"])
        self.c_res.setItemData(0, "保持原始分辨率不变", Qt.ToolTipRole)
        self.c_res.setItemData(1, "全高清标准，适合PC和电视", Qt.ToolTipRole)
        self.c_res.setItemData(2, "高清标准，适合移动设备", Qt.ToolTipRole)
        self.c_res.setItemData(3, "标清，兼容老旧设备", Qt.ToolTipRole)
        self.c_acodec = QComboBox()
        self.c_acodec.addItems(["AAC(通用)", "MP3", "Copy(复制)", "None(移除音频)"])
        self.c_acodec.setItemData(0, "推荐：MP4标准音频，音质与体积平衡极佳", Qt.ToolTipRole)
        self.c_acodec.setItemData(1, "经典格式，兼容性极高", Qt.ToolTipRole)
        self.c_acodec.setItemData(2, "不处理音频，直接复制原音轨", Qt.ToolTipRole)
        self.c_acodec.setItemData(3, "删除所有音频流，仅保留画面", Qt.ToolTipRole)
        self.c_abit = QComboBox()
        self.c_abit.addItems(["128k", "192k", "320k"])
        self.c_abit.setItemData(0, "标准网络音质，人声清晰 (推荐)", Qt.ToolTipRole)
        self.c_abit.setItemData(1, "较高音质，音乐细节更好", Qt.ToolTipRole)
        self.c_abit.setItemData(2, "接近无损音质，体积较大", Qt.ToolTipRole)
        self.c_codec.currentIndexChanged.connect(self.update_command_preview)
        self.c_codec.currentIndexChanged.connect(self.update_crf_by_codec)
        self.c_codec.currentIndexChanged.connect(self.update_hw_for_codec)
        self.c_preset.currentIndexChanged.connect(self.update_command_preview)
        self.c_codec.currentIndexChanged.connect(self.update_preset_options) 
        self.c_res.currentIndexChanged.connect(self.update_command_preview)
        self.c_acodec.currentIndexChanged.connect(self.update_command_preview)
        self.c_abit.currentIndexChanged.connect(self.update_command_preview)
        self.c_hw.setCurrentIndex(0)
        crf_widget = QWidget()
        crf_widget.setObjectName("inputContainer")
        crf_layout = QHBoxLayout(crf_widget)
        crf_layout.setContentsMargins(5, 1, 1, 1)
        crf_layout.setSpacing(5)
        self.rb_crf = QRadioButton()
        self.rb_crf.setChecked(True)
        self.rb_crf.setToolTip("恒定质量模式(CRF)：优先保证画质，动态调整码率 (推荐)")
        self.e_crf = QLineEdit("32")
        self.e_crf.setObjectName("lineEditInContainer")
        self.e_crf.setToolTip("CRF值(0-51)：数值越小画质越好，体积越大\n建议范围：H.264(18-28), H.265(20-30)")
        self.e_crf.setValidator(QIntValidator(0, 51, self))
        crf_layout.addWidget(self.rb_crf)
        crf_layout.addWidget(self.e_crf)
        pass_widget = QWidget()
        pass_widget.setObjectName("inputContainer")
        pass_layout = QHBoxLayout(pass_widget)
        pass_layout.setContentsMargins(5, 1, 1, 1)
        pass_layout.setSpacing(5)
        self.rb_2pass = QRadioButton()
        self.rb_2pass.setToolTip("指定码率模式(2-Pass)：严格控制输出体积，适合限制文件大小的场景")
        self.e_bit = QLineEdit("2000kbps")
        self.e_bit.setEnabled(False)
        self.e_bit.setObjectName("lineEditInContainer")
        self.e_bit.setToolTip("目标平均码率(kbps)：数值越大画质越好")
        self.e_bit.setValidator(QIntValidator(1, 999999, self))
        pass_layout.addWidget(self.rb_2pass)
        pass_layout.addWidget(self.e_bit)
        self.bg_q = QButtonGroup(self)
        self.bg_q.addButton(self.rb_crf)
        self.bg_q.addButton(self.rb_2pass)
        self.rb_crf.toggled.connect(self.update_quality_controls)
        self.e_crf.textChanged.connect(self.update_command_preview)
        self.e_bit.textChanged.connect(self.update_command_preview)
        settings_layout.addWidget(create_setting_widget("目标格式：", self.c_fmt), 0, 0)
        settings_layout.addWidget(create_setting_widget("硬件加速：", self.c_hw), 0, 1)
        settings_layout.addWidget(create_setting_widget("视频编码：", self.c_codec), 0, 2)
        settings_layout.addWidget(create_setting_widget("速度预设：", self.c_preset), 1, 0)
        settings_layout.addWidget(create_setting_widget("设分辨率：", self.c_res), 1, 1)
        settings_layout.addWidget(create_setting_widget("音频编码：", self.c_acodec), 1, 2)
        settings_layout.addWidget(create_setting_widget("音频码率：", self.c_abit), 2, 0)
        settings_layout.addWidget(create_setting_widget("视频质量：", crf_widget), 2, 1)
        settings_layout.addWidget(create_setting_widget("视频码率：", pass_widget), 2, 2)
        self.main_layout.addWidget(settings_group)
        preview_group = QGroupBox("当前命令")
        preview_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setContentsMargins(15, 15, 15, 15)
        self.text_preview = QTextEdit()
        self.text_preview.setReadOnly(True)
        self.text_preview.setStyleSheet("background-color: #F8F9FA; color: #555; font-family: Consolas, monaco, monospace; border: 1px dashed #CCC;")
        preview_layout.addWidget(self.text_preview)
        self.main_layout.addWidget(preview_group)
        self.lbl_status = QLabel("准备就绪")
        font = self.lbl_status.font()
        font.setBold(True)
        self.lbl_status.setFont(font)
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.main_layout.addWidget(self.lbl_status)
        self.log_txt = QTextEdit()
        self.log_txt.setReadOnly(True)
        self.log_txt.setPlaceholderText("运行日志将在此显示...")
        action_layout = QHBoxLayout()
        action_layout.setSpacing(10)
        self.p_bar = QProgressBar()
        self.p_bar.setRange(0, 100)
        self.p_bar.setValue(0)
        self.p_bar.setTextVisible(True)
        self.btn_clear_log = QPushButton("清空")
        self.btn_clear_log.setObjectName("btn_gray")
        self.btn_clear_log.clicked.connect(self.log_txt.clear)
        self.btn_run = QPushButton("开始")
        self.btn_run.setObjectName("btn_blue")
        self.btn_run.clicked.connect(self.toggle_run)
        action_layout.addWidget(self.btn_clear_log)
        action_layout.addWidget(self.p_bar)
        action_layout.addWidget(self.btn_run)
        self.main_layout.addLayout(action_layout)
        self.main_layout.addWidget(self.log_txt)
    def resizeEvent(self, event):
        base_w, base_h = self.base_size
        curr_w, curr_h = self.width(), self.height()
        scale = min(curr_w / base_w, curr_h / base_h)
        if scale > 1.0: scale = 1.0
        self.apply_styles(scale)
        self.update_layout_scaling(scale)
        super().resizeEvent(event)
    def update_layout_scaling(self, scale):
        spacing = int(10 * scale)
        margin = int(15 * scale)
        self.main_layout.setSpacing(spacing)
        self.main_layout.setContentsMargins(margin, margin, margin, margin)
        for layout in self.findChildren(QLayout):
            layout.setSpacing(spacing)
            if isinstance(layout.parent(), QGroupBox):
                layout.setContentsMargins(margin, margin, margin, margin)
        self.list_b.setMaximumHeight(int(80 * scale))
        self.list_b.setMinimumHeight(int(20 * scale))
        self.text_preview.setMaximumHeight(int(65 * scale))
        self.text_preview.setMinimumHeight(int(20 * scale))
    def apply_styles(self, scale):
        font_size = max(1, int(10 * scale))
        padding = int(4 * scale)
        btn_padding_v = int(6 * scale)
        btn_padding_h = int(12 * scale)
        progress_height = int(28 * scale)
        group_margin_top = int(10 * scale)
        style = f"""
        * {{ font-family: "Microsoft YaHei", "Segoe UI", sans-serif; font-size: {font_size}pt; }}
        QMainWindow, QWidget {{ background-color: #FFFFFF; }}
        QLabel {{color: #333333; }}
        QLineEdit, QComboBox, QTextEdit, QGroupBox, QTabWidget::pane, QListWidget {{ border: 1px solid #E0E0E0; background-color: #FFFFFF; border-radius: 4px; padding: {padding}px; }}
        QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QListWidget:focus {{ border: 1px solid #007bff; }}
        QWidget#inputContainer {{ border: 1px solid #E0E0E0; background-color: #FFFFFF; border-radius: 4px; }}
        QWidget#inputContainer:hover {{ border: 1px solid #007bff; }}
        QLineEdit#lineEditInContainer {{ border: none; background-color: transparent; padding: {padding}px; }}
        QGroupBox {{ font-weight: bold; margin-top: {group_margin_top + 0}px; border: 1px solid #E0E0E0; border-radius: 4px; padding-top: 10px; }}
        QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; padding: 0 3px; left: 10px; bottom: 0px; }}
        QPushButton {{ color: white; padding: {btn_padding_v}px {btn_padding_h}px; border: none; border-radius: 4px;}}
        QPushButton#btn_green {{ background-color: #28a745; }}
        QPushButton#btn_green:hover {{ background-color: #218838; }}
        QPushButton#btn_orange {{ background-color: #fd7e14; }}
        QPushButton#btn_orange:hover {{ background-color: #e36d0d; }}
        QPushButton#btn_blue {{ background-color: #007bff; }}
        QPushButton#btn_blue:hover {{ background-color: #0069d9; }}
        QPushButton#btn_red {{ background-color: #dc3545; }}
        QPushButton#btn_red:hover {{ background-color: #c82333; }}
        QPushButton#btn_cyan {{ background-color: #17a2b8; }}
        QPushButton#btn_cyan:hover {{ background-color: #138496; }}
        QPushButton#btn_gray {{ background-color: #6c757d; }}
        QPushButton#btn_gray:hover {{ background-color: #5a6268; }}
        QProgressBar {{ border: 1px solid #E0E0E0; border-radius: 4px; text-align: center; height: {progress_height}px; }} 
        QProgressBar::chunk {{ background-color: #28a745; }}
        """
        self.setStyleSheet(style)
        self.text_preview.setStyleSheet(f"background-color: #F8F9FA; color: #555; font-family: Consolas, monaco, monospace; font-size: {max(1, int(13 * scale))}px; border: 1px dashed #CCC;")
    def update_preset_options(self):
        hw_idx = self.c_hw.currentIndex()
        codec_idx = self.c_codec.currentData(Qt.UserRole)
        if codec_idx is None: codec_idx = 1
        self.c_preset.clear()
        presets = []
        tooltips = []
        default_preset = ""
        if hw_idx == 0: 
            if codec_idx in [1, 2]:
                presets = ["veryslow", "slower", "slow", "medium", "fast", "faster", "veryfast", "superfast", "ultrafast"]
                tooltips = ["极慢 (压缩率最高)", "很慢", "慢", "中等 (平衡推荐)", "快", "较快", "很快", "超快", "极速 (压缩率最低)"]
                default_preset = "medium"
            else: 
                presets = [str(i) for i in range(0, 14)]
                tooltips = [
                    "0: 极限压缩 (无尽等待)", "1: 极限压缩 (极慢)", "2: 极高压缩 (很慢)", "3: 很高压缩 (慢)",
                    "4: 最佳质量 (较慢)", "5: 很高质量", "6: 平衡 (推荐)", "7: 优秀", "8: 速度均衡", 
                    "9: 较快", "10: 快", "11: 超快", "12: 极速", "13: 实时"
                ]
                default_preset = "8" if codec_idx == 0 else "6"
        elif hw_idx == 1:
            presets = [f"p{i}" for i in range(1, 8)]
            tooltips = ["p1: 最快", "p2: 较快", "p3: 快速", "p4: 中等(平衡)", "p5: 慢速", "p6: 较慢", "p7: 最慢(最佳画质)"]
            default_preset = "p7" if codec_idx in [1, 2] else "p4"
        elif hw_idx == 2: 
            presets = ["veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"]
            tooltips = ["最快", "较快", "快速", "中等", "慢速", "较慢", "最慢"]
            default_preset = "medium"
        elif hw_idx == 3: 
            presets = ["speed", "balanced", "quality"]
            tooltips = ["速度优先", "均衡", "画质优先"]
            default_preset = "balanced"
        self.c_preset.addItems(presets)
        for i, tooltip in enumerate(tooltips):
            self.c_preset.setItemData(i, tooltip, Qt.ToolTipRole)
        self.c_preset.setCurrentText(default_preset)
    def update_quality_controls(self, is_crf):
        self.e_crf.setEnabled(is_crf)
        self.e_bit.setEnabled(not is_crf)
        self.update_command_preview()
    def update_command_preview(self):
        """命令预览防抖优化：延迟100ms执行，避免频繁重建"""
        self.preview_update_timer.stop()
        self.preview_update_timer.start(100)
    
    def _do_update_command_preview(self):
        """实际执行命令预览更新"""
        if not hasattr(self, "text_preview") or not hasattr(self, "c_codec"): return
        try:
            cfg = self.get_config()
            output_path = self.out_edit.text() or "output.mp4"
            dummy_worker = CompressWorker("input.mp4", output_path, cfg)
            cmds = dummy_worker.build_ffmpeg_commands(preview=True)
            preview_text = "\n".join([" ".join(f'"{p}"' if " " in p else p for p in cmd) for cmd in cmds])
            self.text_preview.setText(preview_text)
        except Exception:
            self.text_preview.setText("命令预览生成中...")
    def update_crf_by_codec(self):
        idx = self.c_codec.currentData(Qt.UserRole)
        if idx == 0: self.e_crf.setText("32")
        elif idx == 1: self.e_crf.setText("32")
        elif idx == 2: self.e_crf.setText("23")
        elif idx == 3: self.e_crf.setText("32")
    def update_hw_for_codec(self):
        idx = self.c_codec.currentData(Qt.UserRole)
        if idx == 0:
            if self.c_hw.currentIndex() != 0:
                self.c_hw.setCurrentIndex(0)
    def setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        icon = self.windowIcon()
        self.tray_icon.setIcon(icon)
        self.tray_icon.activated.connect(self._on_tray_activated)
        menu = QMenu()
        act_open = QAction("打开面板", self)
        act_open.triggered.connect(self.show_and_activate)
        act_exit = QAction("退出程序", self)
        act_exit.triggered.connect(self._quit_app)
        menu.addAction(act_open)
        menu.addAction(act_exit)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.show()
    
    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.show_and_activate()
    
    def show_and_activate(self):
        self.showNormal()
        self.activateWindow()
        self.raise_()
    
    def _quit_app(self):
        self._really_quit = True
        QApplication.quit()
    
    def changeEvent(self, event):
        if event.type() == event.WindowStateChange:
            if self.isMinimized():
                self.hide()
                self.tray_icon.showMessage("视频极致压缩", "程序已最小化到托盘，双击图标恢复", QSystemTrayIcon.Information, 2000)
                event.ignore()
                return
        super().changeEvent(event)
    def probe_and_setup_hardware_options(self):
        """硬件检测，优先读取缓存（新增优化）"""
        cache_path = os.path.join(os.path.dirname(get_log_path()), "hw_cache.json")
        
        # 尝试读取缓存
        if os.path.exists(cache_path):
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                    # 检查缓存时间（24小时内有效）
                    cache_time = cache_data.get('timestamp', 0)
                    if time.time() - cache_time < MainWindow.HW_CACHE_EXPIRE_SECONDS:
                        self.hw_support = cache_data.get('hw_support', {})
                        self.apply_hw_support_to_ui()
                        self.log_msg("✓ 已加载硬件检测缓存（如需重新检测请删除缓存文件）", "info")
                        return
            except (json.JSONDecodeError, KeyError, OSError):
                pass
        
        # 执行检测
        self.hw_support = {
            'cpu': {'name': 'Unknown'},
            'nvidia': {'found': False, 'av1_enc': False, 'name': ''},
            'intel': {'found': False, 'av1_enc': False, 'name': ''},
            'amd': {'found': False, 'av1_enc': False, 'name': ''},
        }
        if sys.platform != "win32":
             self.apply_hw_support_to_ui()
             return
        startupinfo, creationflags = get_subprocess_flags()
        ps_cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
        try:
            cpu_proc = subprocess.run(
                ps_cmd + ["Get-CimInstance -ClassName Win32_Processor | Select-Object -ExpandProperty Name"],
                capture_output=True, text=True, startupinfo=startupinfo, creationflags=creationflags, timeout=10, errors='ignore'
            )
            cpu_name = cpu_proc.stdout.strip()
            self.hw_support['cpu']['name'] = cpu_name if cpu_name else 'CPU'
        except Exception:
            self.hw_support['cpu']['name'] = 'CPU'
        try:
            result = subprocess.run([get_bin("ffmpeg"), "-hide_banner", "-encoders"], capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=5, startupinfo=startupinfo, creationflags=creationflags)
            encoders_text = result.stdout + result.stderr
            has_nvenc = bool(re.search(r"^\s*V.*_nvenc\s", encoders_text, re.MULTILINE))
            has_qsv = bool(re.search(r"^\s*V.*_qsv\s", encoders_text, re.MULTILINE))
            has_amf = bool(re.search(r"^\s*V.*_amf\s", encoders_text, re.MULTILINE))
            has_av1_nvenc = bool(re.search(r"^\s*V.*av1_nvenc\s", encoders_text, re.MULTILINE))
            has_av1_qsv = bool(re.search(r"^\s*V.*av1_qsv\s", encoders_text, re.MULTILINE))
            has_av1_amf = bool(re.search(r"^\s*V.*av1_amf\s", encoders_text, re.MULTILINE))
            def check_hw_av1(enc):
                try:
                    cmd = [get_bin("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=size=32x32:duration=0.1", "-c:v", enc, "-f", "null", "-"]
                    return subprocess.run(cmd, startupinfo=startupinfo, creationflags=creationflags, timeout=3).returncode == 0
                except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                    return False
            if has_av1_nvenc: has_av1_nvenc = check_hw_av1("av1_nvenc")
            if has_av1_qsv: has_av1_qsv = check_hw_av1("av1_qsv")
            if has_av1_amf: has_av1_amf = check_hw_av1("av1_amf")
            if has_nvenc or has_qsv or has_amf:
                gpu_proc = subprocess.run(
                    ps_cmd + ["Get-CimInstance -ClassName Win32_VideoController | Select-Object -ExpandProperty Name"],
                    capture_output=True, text=True, startupinfo=startupinfo, creationflags=creationflags, timeout=10, errors='ignore'
                )
                gpu_names = [line.strip() for line in gpu_proc.stdout.strip().split('\n') if line.strip()]
                for name in gpu_names:
                    lname = name.lower()
                    if 'nvidia' in lname or 'geforce' in lname:
                        self.hw_support['nvidia']['found'] = has_nvenc
                        self.hw_support['nvidia']['name'] = name
                        self.hw_support['nvidia']['av1_enc'] = has_av1_nvenc
                    elif 'intel' in lname:
                        self.hw_support['intel']['found'] = has_qsv
                        self.hw_support['intel']['name'] = name
                        self.hw_support['intel']['av1_enc'] = has_av1_qsv
                    elif 'amd' in lname or 'radeon' in lname:
                        self.hw_support['amd']['found'] = has_amf
                        self.hw_support['amd']['name'] = name
                        self.hw_support['amd']['av1_enc'] = has_av1_amf
        except FileNotFoundError:
            self.log_msg("错误: 未在程序目录或环境变量中找到 ffmpeg.exe。", "error")
        except subprocess.TimeoutExpired:
            self.log_msg("错误: 硬件检测命令运行超时。", "error")
        except Exception as e:
            self.log_msg(f"硬件检测时发生未知错误: {e}", "error")
        
        # 保存缓存
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'timestamp': time.time(),
                    'hw_support': self.hw_support
                }, f, ensure_ascii=False, indent=2)
            self.log_msg(f"✓ 硬件检测完成，缓存已保存至: {cache_path}", "info")
        except Exception as e:
            self.log_msg(f"缓存保存失败: {e}", "warning")
        
        self.apply_hw_support_to_ui()
    
    def apply_hw_support_to_ui(self):
        """将硬件支持信息应用到UI"""
        self.c_hw.setItemText(0, "CPU")
        self.c_hw.setItemData(0, self.hw_support['cpu']['name'], Qt.ToolTipRole)
        self.c_hw.model().item(1).setEnabled(self.hw_support['nvidia']['found'])
        if self.hw_support['nvidia']['found']:
            self.c_hw.setItemText(1, "NVIDIA")
            self.c_hw.setItemData(1, self.hw_support['nvidia']['name'], Qt.ToolTipRole)
        self.c_hw.model().item(2).setEnabled(self.hw_support['intel']['found'])
        if self.hw_support['intel']['found']:
            self.c_hw.setItemText(2, "Intel")
            self.c_hw.setItemData(2, self.hw_support['intel']['name'], Qt.ToolTipRole)
        self.c_hw.model().item(3).setEnabled(self.hw_support['amd']['found'])
        if self.hw_support['amd']['found']:
            self.c_hw.setItemText(3, "AMD")
            self.c_hw.setItemData(3, self.hw_support['amd']['name'], Qt.ToolTipRole)
        if self.c_hw.isEnabled() and not self.c_hw.model().item(self.c_hw.currentIndex()).isEnabled():
            self.log_msg(f"提示: 当前选中的硬件加速器 [{self.c_hw.itemText(self.c_hw.currentIndex())}] 不可用，已自动切换至CPU。", "warning")
            self.c_hw.setCurrentIndex(0)
        self.c_hw.currentIndexChanged.connect(self.update_ui_for_hw)
        self.update_ui_for_hw()
    def update_ui_for_hw(self):
        self.update_preset_options()
        self.update_codec_options_for_hw()
        self.update_command_preview()
    def update_codec_options_for_hw(self):
        curr_id = self.c_codec.currentData(Qt.UserRole)
        if curr_id is None: curr_id = 1
        hw_idx = self.c_hw.currentIndex()
        all_codecs = [
            ("SVT-AV1", "CPU软解AV1，高压缩率，画质优但速度较慢", 0),
            ("H.265", "HEVC高效编码，体积比H.264小约50% (推荐)", 1),
            ("H.264", "AVC通用编码，兼容性之王，所有设备均可播放", 2),
            ("AV1", "标准AV1，开源免专利费，未来主流", 3),
            ("Copy", "直接复制视频流，不重新编码，极速", 4)
        ]
        av1_supported = False
        if hw_idx == 1: av1_supported = self.hw_support.get('nvidia', {}).get('av1_enc', False)
        elif hw_idx == 2: av1_supported = self.hw_support.get('intel', {}).get('av1_enc', False)
        elif hw_idx == 3: av1_supported = self.hw_support.get('amd', {}).get('av1_enc', False)
        available = []
        unavailable = []
        for name, tip, lid in all_codecs:
            is_enabled = True
            if lid == 0: 
                if hw_idx != 0: is_enabled = False
            elif lid == 3: 
                if not av1_supported: is_enabled = False
            if is_enabled:
                available.append((name, tip, lid))
            else:
                unavailable.append((name, tip, lid))
        self.c_codec.blockSignals(True)
        self.c_codec.clear()
        for name, tip, lid in available:
            self.c_codec.addItem(name, lid)
            self.c_codec.setItemData(self.c_codec.count()-1, tip, Qt.ToolTipRole)
        for name, tip, lid in unavailable:
            self.c_codec.addItem(name, lid)
            self.c_codec.setItemData(self.c_codec.count()-1, tip, Qt.ToolTipRole)
            self.c_codec.model().item(self.c_codec.count()-1).setEnabled(False)
        idx_to_select = -1
        for i in range(self.c_codec.count()):
            if self.c_codec.itemData(i, Qt.UserRole) == curr_id:
                if self.c_codec.model().item(i).isEnabled():
                    idx_to_select = i
                break
        if idx_to_select != -1:
            self.c_codec.setCurrentIndex(idx_to_select)
        else:
            fallback_done = False
            for target_id in [1, 2]:
                for i in range(self.c_codec.count()):
                    if self.c_codec.itemData(i, Qt.UserRole) == target_id:
                        if self.c_codec.model().item(i).isEnabled():
                            self.c_codec.setCurrentIndex(i)
                            fallback_done = True
                            break
                if fallback_done: break
            if not fallback_done and self.c_codec.count() > 0:
                self.c_codec.setCurrentIndex(0)
        self.c_codec.blockSignals(False)
        self.update_crf_by_codec()
        self.update_hw_for_codec()
        self.update_preset_options()
    def get_config(self):
        crf_val = self.e_crf.text().strip()
        try:
            crf_int = max(0, min(63, int(crf_val))) if crf_val else 28
        except ValueError:
            crf_int = 28
        bitrate_val = re.sub(r'[^0-9]', '', self.e_bit.text())
        codec_idx = self.c_codec.currentData(Qt.UserRole)
        return {
            'hw_idx': self.c_hw.currentIndex(),
            'codec_idx': codec_idx if codec_idx is not None else 1,
            'preset': self.c_preset.currentText(),
            'res_idx': self.c_res.currentIndex(),
            'acodec_idx': self.c_acodec.currentIndex(),
            'abitrate': self.c_abit.currentText().replace('k', '') or '128',
            'is_2pass': self.rb_2pass.isChecked(),
            'crf': str(crf_int),
            'bitrate': bitrate_val or '2000',
            'auto_best': self.chk_auto_best.isChecked(),
            'hw_support': getattr(self, 'hw_support', {})
        }
    def toggle_run(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.btn_run.setText("正在停止...")
            self.btn_run.setEnabled(False)
            return
        self.log_txt.clear()
        self.batch_queue = []
        if self.list_b.count() == 0:
            QMessageBox.warning(self, "提示", "请先添加至少一个视频文件。")
            return
        for i in range(self.list_b.count()):
            self.batch_queue.append(self.list_b.item(i).text())
        self.is_batch_mode = self.list_b.count() > 1
        self.current_batch_index = 0
        self.start_next_task()
    
    def _save_remaining_tasks(self):
        """保存剩余任务到设置（崩溃恢复）"""
        if self.batch_queue and self.current_batch_index < len(self.batch_queue):
            remaining_queue = self.batch_queue[self.current_batch_index:]
            s = QSettings("PyFFmpeg", "Fusion_Ultimate_Final")
            s.setValue("batch_queue", remaining_queue)
            s.setValue("batch_index", 0)
            s.sync()
    
    def start_next_task(self):
        if self.current_batch_index >= len(self.batch_queue):
            self.on_all_finished()
            return
        
        # 保存剩余任务（崩溃恢复）
        self._save_remaining_tasks()
        
        in_path = self.batch_queue[self.current_batch_index]
        if not os.path.exists(in_path):
            self.log_msg(f"跳过: 文件不存在 {in_path}", "error")
            self.current_batch_index += 1
            self.start_next_task()
            return
        base, _ = os.path.splitext(in_path)
        ext = self.c_fmt.currentText().lower()
        if not self.is_batch_mode and self.out_edit.text():
            out_path = self.out_edit.text()
        else:
            out_path = f"{base}_out.{ext}"
            counter = 1
            while os.path.exists(out_path):
                out_path = f"{base}_out_{counter}.{ext}"
                counter += 1
        
        out_dir = os.path.dirname(out_path)
        if out_dir and not os.path.exists(out_dir):
            try:
                os.makedirs(out_dir)
            except OSError as e:
                self.log_msg(f"错误: 无法创建输出目录 {out_dir}: {e}", "error")
                self.current_batch_index += 1
                self.start_next_task()
                return
        
        if self.worker:
            try:
                self.worker.log_signal.disconnect(self.log_msg)
                self.worker.progress_signal.disconnect(self.p_bar.setValue)
                self.worker.settings_changed_signal.disconnect(self.apply_optimized_settings)
                self.worker.estimate_signal.disconnect(self.show_estimate_info)
                self.worker.status_signal.disconnect(self.lbl_status.setText)
                self.worker.finished_signal.disconnect(self.on_task_finished)
            except TypeError:
                pass
        
        self.update_ui_state(True)
        task_suffix = f" ({self.current_batch_index + 1}/{len(self.batch_queue)})"
        self.log_msg(f"任务 [{self.current_batch_index+1}/{len(self.batch_queue)}]: {os.path.basename(in_path)}", "info")
        self.lbl_status.setText(f"正在处理: {os.path.basename(in_path)}{task_suffix}")
        self.worker = CompressWorker(in_path, out_path, self.get_config(), self.chk_smart.isChecked(), self.chk_force.isChecked(), task_suffix=task_suffix)
        self.worker.log_signal.connect(self.log_msg)
        self.worker.progress_signal.connect(self.p_bar.setValue)
        self.worker.settings_changed_signal.connect(self.apply_optimized_settings)
        self.worker.estimate_signal.connect(self.show_estimate_info)
        self.worker.status_signal.connect(self.lbl_status.setText)
        self.worker.finished_signal.connect(self.on_task_finished)
        self.worker.start()
    def on_task_finished(self, success):
        was_cancelled = self.worker and self.worker.is_cancelled
        if was_cancelled and self.is_batch_mode:
            remaining = len(self.batch_queue) - self.current_batch_index - 1
            if remaining > 0:
                reply = QMessageBox.question(
                    self,
                    "任务已取消",
                    f"还有 {remaining} 个任务未完成。\n\n是否继续处理剩余任务？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )
                if reply == QMessageBox.Yes:
                    self.current_batch_index += 1
                    QTimer.singleShot(MainWindow.TASK_DELAY_MS, self.start_next_task)
                    return
        if was_cancelled:
            self.on_all_finished()
            return
        self.current_batch_index += 1
        if self.is_batch_mode:
            QTimer.singleShot(MainWindow.TASK_DELAY_MS, self.start_next_task)
        else:
            self.on_all_finished()
    def on_all_finished(self):
        is_cancelled = self.worker and self.worker.is_cancelled
        self.update_ui_state(False)
        
        # 新增：清空已完成的任务记录（断点续传功能）
        s = QSettings("PyFFmpeg", "Fusion_Ultimate_Final")
        s.remove("batch_queue")
        s.remove("batch_index")
        
        if is_cancelled:
            self.lbl_status.setText("操作已取消")
            self.p_bar.setValue(0)
        else:
            self.lbl_status.setText("队列完成")
            self.p_bar.setValue(100)
            QApplication.beep()
            if self.chk_sd.isChecked():
                self._schedule_shutdown()
    
    def _schedule_shutdown(self):
        """安全关机：检查权限并反馈结果"""
        shutdown_success = False
        shutdown_msg = ""
        if sys.platform == "win32":
            try:
                result = subprocess.run(
                    ["shutdown", "/s", "/t", "30"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    shutdown_success = True
                    shutdown_msg = "系统将在30秒后关机（可在CMD运行 'shutdown /a' 取消）"
                else:
                    shutdown_msg = f"关机命令执行失败，可能需要管理员权限。错误: {result.stderr.strip() or result.returncode}"
            except Exception as e:
                shutdown_msg = f"关机命令执行异常: {e}"
        elif sys.platform == "linux":
            try:
                result = subprocess.run(["shutdown", "-h", "+1"], capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    shutdown_success = True
                    shutdown_msg = "系统将在1分钟后关机"
                else:
                    shutdown_msg = f"关机命令执行失败，可能需要root权限。错误: {result.stderr.strip()}"
            except Exception as e:
                shutdown_msg = f"关机命令执行异常: {e}"
        elif sys.platform == "darwin":
            try:
                result = subprocess.run(["shutdown", "-h", "+1"], capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    shutdown_success = True
                    shutdown_msg = "系统将在1分钟后关机"
                else:
                    shutdown_msg = f"关机命令执行失败，可能需要sudo权限。错误: {result.stderr.strip()}"
            except Exception as e:
                shutdown_msg = f"关机命令执行异常: {e}"
        
        if shutdown_success:
            self.log_msg(f"⏻ {shutdown_msg}", "summary")
            QMessageBox.information(self, "关机提醒", shutdown_msg)
        else:
            self.log_msg(f"⚠ {shutdown_msg}", "error")
            QMessageBox.warning(self, "关机失败", shutdown_msg)
    def update_ui_state(self, running):
        if running:
            self.btn_run.setText("取消"); self.btn_run.setObjectName("btn_red")
            self.list_b.setEnabled(False)
            self.animation_timer.start(50)
        else:
            self.btn_run.setText("开始"); self.btn_run.setObjectName("btn_blue")
            self.btn_run.setEnabled(True)
            self.list_b.setEnabled(True)
            self.animation_timer.stop()
            self.lbl_status.setStyleSheet("color: #333333;")
        self.style().unpolish(self.btn_run); self.style().polish(self.btn_run)
    def log_msg(self, msg, level):
        colors = {"info": "#333333", "warning": "#f39c12", "error": "#c0392b", "summary": "#27ae60"}
        self.log_txt.append(f"<span style='color:{colors.get(level, 'black')}'>{msg}</span>")
        self.log_txt.moveCursor(QTextCursor.End)
    def apply_optimized_settings(self, cfg):
        hw_idx = cfg.get('hw_idx', 0)
        codec_idx = cfg.get('codec_idx', 1)
        self.c_hw.setCurrentIndex(hw_idx)
        for i in range(self.c_codec.count()):
            if self.c_codec.itemData(i, Qt.UserRole) == codec_idx:
                self.c_codec.setCurrentIndex(i)
                break
        self.c_preset.setCurrentText(str(cfg.get('preset', 'medium')))
        self.e_crf.setText(str(cfg.get('crf', 28)))
        if not cfg.get('is_2pass', False):
            self.rb_crf.setChecked(True)
    
    def show_estimate_info(self, info):
        if info:
            self.log_msg(f"📊 {info}", "summary")
    
    def update_label_color(self):
        self.hue_value = (self.hue_value + 5) % 360
        color = QColor.fromHsl(self.hue_value, 240, 120)
        palette = self.lbl_status.palette()
        palette.setColor(self.lbl_status.foregroundRole(), color)
        self.lbl_status.setPalette(palette)
    def sel_out(self):
        ext = self.c_fmt.currentText().lower()
        f, _ = QFileDialog.getSaveFileName(self, "保存", self.out_edit.text(), f"File (*.{ext})")
        if f: self.out_edit.setText(f)
    def on_list_changed(self):
        count = self.list_b.count()
        is_single_mode = (count == 1)
        self.out_edit.setEnabled(is_single_mode)
        if is_single_mode:
            self.out_edit.setPlaceholderText("默认会在原视频目录下自动生成...")
            file_path = self.list_b.item(0).text()
            self.auto_out_path(file_path)
        else:
            self.out_edit.clear()
            if count > 1:
                self.out_edit.setPlaceholderText("批量模式下将自动生成各文件输出路径")
            else:
                self.out_edit.setPlaceholderText("添加单个文件后可自定义输出路径...")
    def auto_out_path(self, file_path):
        if not file_path: return
        base, _ = os.path.splitext(file_path)
        ext = self.c_fmt.currentText().lower()
        self.out_edit.setText(f"{base}_out.{ext}")
    def update_ui_logic(self):
        if self.list_b.count() == 1:
            self.auto_out_path(self.list_b.item(0).text())
        self.update_output_extension()
    def set_codec_by_id(self, target_id):
        for i in range(self.c_codec.count()):
            if self.c_codec.itemData(i, Qt.UserRole) == target_id:
                self.c_codec.setCurrentIndex(i)
                return True
        return False
    
    def update_output_extension(self):
        current_path = self.out_edit.text()
        if not current_path: return
        base, _ = os.path.splitext(current_path)
        ext = self.c_fmt.currentText().lower()
        self.out_edit.setText(f"{base}.{ext}")
        if ext in ["mp3", "wav"]:
            self.set_codec_by_id(4) 
            self.c_acodec.setCurrentIndex(0 if ext == "wav" else 1)
        else:
            if self.c_codec.currentData(Qt.UserRole) == 4:
                self.set_codec_by_id(1) 
        self.update_command_preview()
    def add_batch(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "添加文件", "", "Video (*.mp4 *.mkv *.mov *.avi);;All (*.*)")
        for f in fs: self.list_b.add_file_item(f)
    def load_settings(self):
        s = QSettings("PyFFmpeg", "Fusion_Ultimate_Final")
        if s.value("geo"): self.restoreGeometry(s.value("geo"))
        
        # 新增：加载批量任务队列（断点续传功能）
        saved_queue = s.value("batch_queue", [])
        saved_index = s.value("batch_index", 0)
        if saved_queue and isinstance(saved_queue, list) and len(saved_queue) > 0:
            reply = QMessageBox.question(
                self, 
                "发现未完成任务", 
                f"检测到上次有 {len(saved_queue)} 个任务未完成，是否继续？\n\n点击【是】继续未完成任务\n点击【否】清空任务列表",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )
            if reply == QMessageBox.Yes:
                for file_path in saved_queue:
                    if os.path.exists(file_path):
                        self.list_b.add_file_item(file_path)
                self.log_msg(f"✓ 已恢复 {len(saved_queue)} 个未完成任务", "info")
            else:
                s.remove("batch_queue")
                s.remove("batch_index")
    def closeEvent(self, e):
        if not getattr(self, '_really_quit', False):
            e.ignore()
            self.hide()
            self.tray_icon.showMessage("视频极致压缩", "程序已最小化到托盘，右键托盘图标可退出", QSystemTrayIcon.Information, 2000)
            return
        
        s = QSettings("PyFFmpeg", "Fusion_Ultimate_Final")
        s.setValue("geo", self.saveGeometry())
        
        # 新增：保存未完成的批量任务（断点续传功能）
        if self.worker and self.worker.isRunning():
            # 保存当前队列和进度
            if self.batch_queue and self.current_batch_index < len(self.batch_queue):
                remaining_queue = self.batch_queue[self.current_batch_index:]
                s.setValue("batch_queue", remaining_queue)
                s.setValue("batch_index", 0)
            self.worker.stop()
            self.worker.wait()
        else:
            # 清空已完成的任务记录
            s.remove("batch_queue")
            s.remove("batch_index")
        
        self.tray_icon.hide()
        e.accept()
if __name__ == "__main__":
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())