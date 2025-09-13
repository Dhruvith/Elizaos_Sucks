#!/usr/bin/env python3
"""Setup script for the Arbitrage Agent."""

import os
import sys
import subprocess
import secrets
import string
from pathlib import Path


def generate_secret_key(length: int = 32) -> str:
    """Generate a secure secret key."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def create_env_file():
    """Create .env file from template."""
    env_file = Path(".env")
    env_example = Path("env.example")
    
    if env_file.exists():
        print("✅ .env file already exists")
        return
    
    if not env_example.exists():
        print("❌ env.example file not found")
        return
    
    # Read template
    with open(env_example, 'r') as f:
        content = f.read()
    
    # Generate secrets
    secret_key = generate_secret_key(32)
    encryption_key = generate_secret_key(32)
    
    # Replace placeholders
    content = content.replace("your-secret-key-here-minimum-32-characters", secret_key)
    content = content.replace("your-encryption-key-here-minimum-32-characters", encryption_key)
    
    # Write .env file
    with open(env_file, 'w') as f:
        f.write(content)
    
    print("✅ Created .env file with generated secrets")


def create_bookmaker_config():
    """Create bookmaker config from template."""
    config_file = Path("config/bookmakers.yaml")
    config_example = Path("config/bookmakers.example.yaml")
    
    if config_file.exists():
        print("✅ Bookmaker config already exists")
        return
    
    if not config_example.exists():
        print("❌ Bookmaker config example not found")
        return
    
    # Copy example to actual config
    with open(config_example, 'r') as f:
        content = f.read()
    
    with open(config_file, 'w') as f:
        f.write(content)
    
    print("✅ Created bookmaker config from template")
    print("⚠️  Please update config/bookmakers.yaml with your actual API keys")


def install_dependencies():
    """Install Python dependencies."""
    print("📦 Installing Python dependencies...")
    
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], 
                      check=True, capture_output=True)
        print("✅ Dependencies installed successfully")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install dependencies: {e}")
        print(f"Error output: {e.stderr.decode()}")
        return False
    
    return True


def run_database_migrations():
    """Run database migrations."""
    print("🗄️  Running database migrations...")
    
    try:
        # Initialize Alembic
        subprocess.run(["alembic", "init", "alembic"], check=True, capture_output=True)
        
        # Create initial migration
        subprocess.run(["alembic", "revision", "--autogenerate", "-m", "Initial migration"], 
                      check=True, capture_output=True)
        
        # Run migrations
        subprocess.run(["alembic", "upgrade", "head"], check=True, capture_output=True)
        
        print("✅ Database migrations completed")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to run migrations: {e}")
        print(f"Error output: {e.stderr.decode()}")
        return False
    
    return True


def create_directories():
    """Create necessary directories."""
    directories = [
        "logs",
        "data",
        "monitoring/grafana/dashboards",
        "monitoring/grafana/datasources"
    ]
    
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)
    
    print("✅ Created necessary directories")


def main():
    """Main setup function."""
    print("🚀 Setting up Arbitrage Agent...")
    print("=" * 50)
    
    # Create directories
    create_directories()
    
    # Create configuration files
    create_env_file()
    create_bookmaker_config()
    
    # Install dependencies
    if not install_dependencies():
        print("❌ Setup failed at dependency installation")
        sys.exit(1)
    
    # Run database migrations
    if not run_database_migrations():
        print("❌ Setup failed at database migrations")
        sys.exit(1)
    
    print("=" * 50)
    print("✅ Setup completed successfully!")
    print("\n📋 Next steps:")
    print("1. Update config/bookmakers.yaml with your actual API keys")
    print("2. Update .env file with your database and other settings")
    print("3. Run: python -m arbitrage_agent.main")
    print("\n🐳 Or use Docker:")
    print("docker-compose up -d")
    print("\n📊 Access the dashboard at: http://localhost:8000")
    print("📈 Access Grafana at: http://localhost:3000 (admin/admin)")
    print("🔍 Access Prometheus at: http://localhost:9091")


if __name__ == "__main__":
    main()
