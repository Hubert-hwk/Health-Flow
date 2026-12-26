"""Training API endpoints.

提供数据增强、微调训练、DPO训练等接口。
任务状态持久化至数据库，并在独立有界 Worker 线程池中执行，支持取消信号中断。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schema.train import (
    DataAugmentRequest,
    DataAugmentResponse,
    DPORequest,
    DPOResponse,
    FinetuneRequest,
    FinetuneResponse,
)
from app.service.task_manager import (
    TaskCancelledError,
    get_training_task_manager,
)


router = APIRouter()


def run_data_augmentation(task_id: str, request: DataAugmentRequest) -> None:
    """执行数据增强（独立 Worker 线程任务）。"""
    from app.service.data_augment import AugmentConfig, DataAugmentationPipeline

    manager = get_training_task_manager()
    manager.check_cancelled(task_id)
    manager.update_status(task_id, "STARTING", 0.0)

    try:
        manager.check_cancelled(task_id)
        manager.update_status(task_id, "DOWNLOADING", 0.1)

        config = AugmentConfig(
            target_size=request.target_size,
            source=request.source,
            categories=request.categories
            or [
                "体检报告解读",
                "指标异常问询",
                "科室分诊建议",
                "医疗安全问答",
            ],
        )
        pipeline = DataAugmentationPipeline(config)

        manager.check_cancelled(task_id)
        manager.update_status(task_id, "PROCESSING", 0.3)
        pipeline.run()

        manager.check_cancelled(task_id)
        manager.update_status(task_id, "GENERATING", 0.6)
        output_path = f"./data/augmented_{task_id}.json"
        pipeline.save(output_path)

        stats = pipeline.get_stats()
        manager.check_cancelled(task_id)
        manager.update_status(
            task_id,
            "COMPLETED",
            1.0,
            output_path=output_path,
            stats=stats,
        )
    except TaskCancelledError:
        raise
    except Exception as exc:
        manager.update_status(task_id, "FAILED", 0.0, error=str(exc))


def run_finetune(task_id: str, request: FinetuneRequest) -> None:
    """执行模型微调（独立 Worker 线程任务）。"""
    from app.service.vlm_tuner import VLMTuner, VLMTunerConfig

    manager = get_training_task_manager()
    manager.check_cancelled(task_id)
    manager.update_status(task_id, "STARTING", 0.0)

    try:
        manager.check_cancelled(task_id)
        manager.update_status(task_id, "PREPARING", 0.1)

        config = VLMTunerConfig(
            base_model=request.model_name,
            dataset_path=request.dataset_path,
            output_dir=request.output_dir,
            num_train_epochs=request.num_epochs,
            per_device_train_batch_size=request.batch_size,
            learning_rate=request.learning_rate,
            use_qlora=(request.method == "qlora"),
            lora_rank=request.lora_r,
            lora_alpha=request.lora_alpha,
        )
        tuner = VLMTuner(config)

        manager.check_cancelled(task_id)
        manager.update_status(task_id, "TRAINING", 0.3)
        stats = tuner.train()

        manager.check_cancelled(task_id)
        manager.update_status(task_id, "CHECKPOINTING", 0.8)
        model_path = tuner.save_model()

        manager.check_cancelled(task_id)
        manager.update_status(
            task_id,
            "COMPLETED",
            1.0,
            model_path=str(model_path),
            stats={
                "total_samples": stats.total_samples,
                "trainable_params": stats.trainable_parameters,
                "total_params": stats.total_parameters,
            },
        )
    except TaskCancelledError:
        raise
    except Exception as exc:
        manager.update_status(task_id, "FAILED", 0.0, error=str(exc))


def run_dpo_training(task_id: str, request: DPORequest) -> None:
    """执行 DPO 训练（独立 Worker 线程任务）。"""
    from app.service.safety_dpo import DPOConfig, SafetyDPOTrainer

    manager = get_training_task_manager()
    manager.check_cancelled(task_id)
    manager.update_status(task_id, "STARTING", 0.0)

    try:
        manager.check_cancelled(task_id)
        manager.update_status(task_id, "PREPARING", 0.1)

        config = DPOConfig(
            base_model=request.model_name,
            ref_model=request.model_name,
            dataset_path=request.dataset_path,
            output_dir=request.output_dir,
            num_train_epochs=request.num_epochs,
            per_device_train_batch_size=request.batch_size,
            beta=request.beta,
        )
        trainer = SafetyDPOTrainer(config)

        manager.check_cancelled(task_id)
        manager.update_status(task_id, "TRAINING", 0.3)
        stats = trainer.train()

        manager.check_cancelled(task_id)
        manager.update_status(task_id, "VALIDATING", 0.8)
        model_path = trainer.save_model()

        manager.check_cancelled(task_id)
        manager.update_status(
            task_id,
            "COMPLETED",
            1.0,
            model_path=str(model_path),
            stats={
                "total_pairs": stats.total_pairs,
                "trainable_params": stats.trainable_parameters,
                "total_params": stats.total_parameters,
            },
        )
    except TaskCancelledError:
        raise
    except Exception as exc:
        manager.update_status(task_id, "FAILED", 0.0, error=str(exc))


@router.post("/augment", response_model=DataAugmentResponse)
async def trigger_data_augmentation(request: DataAugmentRequest):
    """触发数据增强任务。"""
    manager = get_training_task_manager()
    task = manager.create_task("augment", request.model_dump())
    manager.submit(task["task_id"], lambda tid: run_data_augmentation(tid, request))
    return DataAugmentResponse(
        task_id=task["task_id"],
        status="QUEUED",
        progress=0.0,
        output_path=None,
    )


@router.get("/augment/{task_id}", response_model=DataAugmentResponse)
async def get_augment_status(task_id: str):
    """获取数据增强任务状态。"""
    task = get_training_task_manager().get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return DataAugmentResponse(
        task_id=task_id,
        status=task["status"],
        progress=task["progress"],
        output_path=task.get("output_path"),
    )


@router.post("/finetune", response_model=FinetuneResponse)
async def trigger_finetune(request: FinetuneRequest):
    """触发模型微调任务。"""
    manager = get_training_task_manager()
    task = manager.create_task("finetune", request.model_dump())
    manager.submit(task["task_id"], lambda tid: run_finetune(tid, request))
    return FinetuneResponse(
        task_id=task["task_id"],
        status="QUEUED",
        progress=0.0,
        model_path=None,
    )


@router.get("/finetune/{task_id}", response_model=FinetuneResponse)
async def get_finetune_status(task_id: str):
    """获取微调任务状态。"""
    task = get_training_task_manager().get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return FinetuneResponse(
        task_id=task_id,
        status=task["status"],
        progress=task["progress"],
        model_path=task.get("model_path"),
    )


@router.post("/dpo", response_model=DPOResponse)
async def trigger_dpo(request: DPORequest):
    """触发 DPO 训练任务。"""
    manager = get_training_task_manager()
    task = manager.create_task("dpo", request.model_dump())
    manager.submit(task["task_id"], lambda tid: run_dpo_training(tid, request))
    return DPOResponse(
        task_id=task["task_id"],
        status="QUEUED",
        progress=0.0,
        model_path=None,
    )


@router.get("/dpo/{task_id}", response_model=DPOResponse)
async def get_dpo_status(task_id: str):
    """获取 DPO 任务状态。"""
    task = get_training_task_manager().get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return DPOResponse(
        task_id=task_id,
        status=task["status"],
        progress=task["progress"],
        model_path=task.get("model_path"),
    )


@router.get("/tasks")
async def list_tasks():
    """列出所有持久化训练任务。"""
    tasks = get_training_task_manager().list_tasks()
    return {
        "tasks": tasks,
        "count": len(tasks),
    }


@router.delete("/task/{task_id}")
async def cancel_task(task_id: str):
    """取消训练任务（同时触发取消信号并尝试中止排队任务）。"""
    manager = get_training_task_manager()
    existing = manager.get_task(task_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    if existing["status"] in {"COMPLETED", "FAILED"}:
        return {"message": "任务已完成或失败，无法取消", "task_id": task_id}

    manager.cancel_task(task_id)
    return {"message": "任务已取消", "task_id": task_id}
