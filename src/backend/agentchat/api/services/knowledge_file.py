import asyncio
from uuid import uuid4

from loguru import logger

from agentchat.database.dao.knowledge_file import KnowledgeFileDao
from agentchat.database.models.knowledge_file import Status
from agentchat.database.models.user import AdminUser
from agentchat.services.rag.handler import RagHandler
from agentchat.services.rag.parser import doc_parser
from agentchat.settings import app_settings


class KnowledgeFileService:
    @classmethod
    def parse_knowledge_file(cls):
        pass

    @classmethod
    async def get_knowledge_file(cls, knowledge_id):
        results = await KnowledgeFileDao.select_knowledge_file(knowledge_id)
        return [res.to_dict() for res in results]

    @classmethod
    async def create_knowledge_file(
        cls,
        file_name: str,
        file_path: str,
        knowledge_id: str,
        user_id: str,
        oss_url: str,
        file_size_bytes,
    ):
        knowledge_file_id = uuid4().hex
        await KnowledgeFileDao.create_knowledge_file(
            knowledge_file_id,
            file_name,
            knowledge_id,
            user_id,
            oss_url,
            file_size_bytes,
        )

        try:
            await cls.update_parsing_status(knowledge_file_id, Status.process)

            chunks = await doc_parser.parse_doc_into_chunks(knowledge_file_id, file_path, knowledge_id)
            chunks = [chunk for chunk in chunks if (chunk.content or "").strip()]
            if not chunks:
                raise ValueError("No valid text chunks were parsed from this file.")

            index_tasks = [RagHandler.index_milvus_documents(knowledge_id, chunks)]
            if app_settings.rag.enable_elasticsearch:
                index_tasks.append(RagHandler.index_es_documents(knowledge_id, chunks))
            await asyncio.gather(*index_tasks)

            await cls.update_parsing_status(knowledge_file_id, Status.success)
            logger.info(
                f"Indexed knowledge file {knowledge_file_id}, chunks={len(chunks)}, knowledge_id={knowledge_id}"
            )
            return knowledge_file_id
        except Exception as err:
            logger.info(f"Create Knowledge File Error: {err}")
            try:
                await RagHandler.delete_documents_es_milvus(knowledge_file_id, knowledge_id)
            except Exception as cleanup_err:
                logger.warning(f"Cleanup failed for knowledge_file_id={knowledge_file_id}: {cleanup_err}")
            await cls.update_parsing_status(knowledge_file_id, Status.fail)
            raise ValueError(f"Create Knowledge File Error: {err}")

    @classmethod
    async def delete_knowledge_file(cls, knowledge_file_id):
        knowledge_file = await cls.select_knowledge_file_by_id(knowledge_file_id)
        await RagHandler.delete_documents_es_milvus(knowledge_file.id, knowledge_file.knowledge_id)
        await KnowledgeFileDao.delete_knowledge_file(knowledge_file_id)

    @classmethod
    async def select_knowledge_file_by_id(cls, knowledge_file_id):
        knowledge_file = await KnowledgeFileDao.select_knowledge_file_by_id(knowledge_file_id)
        return knowledge_file

    @classmethod
    async def verify_user_permission(cls, knowledge_file_id, user_id):
        knowledge_file = await cls.select_knowledge_file_by_id(knowledge_file_id)
        if user_id not in (AdminUser, knowledge_file.user_id):
            raise ValueError("No permission to access this knowledge file.")

    @classmethod
    async def update_parsing_status(cls, knowledge_file_id, status):
        return await KnowledgeFileDao.update_parsing_status(knowledge_file_id, status)
