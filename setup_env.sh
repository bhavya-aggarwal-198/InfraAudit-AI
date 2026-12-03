export PROJECT_ROOT="/run/media/bhavya/New Volume/InfraAudit-AI"

export HF_HOME="$PROJECT_ROOT/models/huggingface"
export HF_HUB_CACHE="$HF_HOME/hub"
export HF_HUB_DISABLE_SYMLINKS_WARNING=1

export OLLAMA_MODELS="$PROJECT_ROOT/models/ollama"
export TORCH_HOME="$PROJECT_ROOT/cache/torch"
export PIP_CACHE_DIR="$PROJECT_ROOT/cache/pip"
export UV_CACHE_DIR="$PROJECT_ROOT/cache/uv"
export npm_config_cache="$PROJECT_ROOT/cache/npm"

export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
export TOKENIZERS_PARALLELISM=false
