import logging
import os
from datetime import datetime

# Provide a helper so other modules can just import `logger`
logger = None

def setup_logger() -> logging.Logger:
    """Sets up the global logger for the application.
    Creates a new log file per run in the logs directory.
    """
    global logger
    if logger is not None:
        return logger
        
    log_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(log_dir, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = os.path.join(log_dir, f"downloader_{timestamp}.log")
    
    # Create the root logger for the app
    new_logger = logging.getLogger("universal_downloader")
    new_logger.setLevel(logging.INFO)
    
    # Prevent adding handlers multiple times
    if not new_logger.handlers:
        file_handler = logging.FileHandler(log_filename, encoding="utf-8")
        file_handler.setLevel(logging.INFO)
        
        # Define formatter
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        file_handler.setFormatter(formatter)
        
        # Add handler
        new_logger.addHandler(file_handler)
        
    logger = new_logger
    return logger

# Initialize logger upon import
setup_logger()
