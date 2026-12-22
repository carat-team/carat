import io
import uuid

from PIL import Image

from carat_backend.domain.auth import User, visible_owner_id
from carat_backend.domain.errors import InvalidInputError, NotFoundError, PhotoObjectMissingError
from carat_backend.domain.models import Photo
from carat_backend.storage.database import SessionFactory
from carat_backend.storage.object_store import PhotoObjectStore
from carat_backend.storage.repositories.photo_deletions import PhotoDeletionRepository
from carat_backend.storage.repositories.products import ProductRepository

# Content type -> (object key extension, Pillow format)
FORMATS = {"image/jpeg": ("jpg", "JPEG"), "image/png": ("png", "PNG"), "image/webp": ("webp", "WEBP")}


class PhotoService:
    def __init__(self, session_factory: SessionFactory, store: PhotoObjectStore, max_size_bytes: int) -> None:
        self._session_factory = session_factory
        self._store = store
        self.max_size_bytes = max_size_bytes

    def add(
        self,
        product_id: uuid.UUID,
        content: bytes,
        content_type: str | None,
        perspective: str,
        package_id: str | None,
        actor: User | None = None,
    ) -> Photo:
        known_format = FORMATS.get(content_type or "")
        if content_type is None or known_format is None:
            raise InvalidInputError({"file": "Допустимы только фото в формате JPEG, PNG или WEBP"})
        extension, image_format = known_format
        if not content:
            raise InvalidInputError({"file": "Файл пустой"})
        if len(content) > self.max_size_bytes:
            raise InvalidInputError({"file": f"Файл больше {self.max_size_bytes // (1024 * 1024)} МБ"})
        if _decoded_format(content) != image_format:
            raise InvalidInputError({"file": "Файл повреждён или не совпадает с указанным форматом"})

        photo_id = uuid.uuid4()
        photo = Photo(
            id=photo_id,
            product_id=product_id,
            perspective=perspective,
            package_id=package_id,
            content_type=content_type,
            size_bytes=len(content),
            # The client's file name is never used
            object_key=f"products/{product_id}/{photo_id}.{extension}",
        )
        owner_id = visible_owner_id(actor)
        with self._session_factory.begin() as session:
            if ProductRepository(session).get(product_id, owner_id) is None:
                raise NotFoundError(f"Product {product_id} not found")

        self._store.put(photo.object_key, content, content_type)
        try:
            with self._session_factory.begin() as session:
                saved = ProductRepository(session).add_photo(
                    photo, owner_id, actor_id=actor.id if actor is not None else None
                )
        except Exception:
            # The row was not committed, so the object must not stay behind
            self._store.delete(photo.object_key)
            raise
        if saved is None:
            # The product was deleted while the photo was uploading
            self._store.delete(photo.object_key)
            raise NotFoundError(f"Product {product_id} not found")
        return saved

    def get_content(self, product_id: uuid.UUID, photo_id: uuid.UUID, actor: User | None = None) -> tuple[Photo, bytes]:
        with self._session_factory.begin() as session:
            photo = ProductRepository(session).get_photo(product_id, photo_id, visible_owner_id(actor))
        if photo is None:
            raise NotFoundError(f"Photo {photo_id} not found")
        try:
            return photo, self._store.get(photo.object_key)
        except PhotoObjectMissingError:
            raise NotFoundError("Фото отсутствует в хранилище") from None

    def delete(self, product_id: uuid.UUID, photo_id: uuid.UUID, actor: User | None = None) -> None:
        with self._session_factory.begin() as session:
            photo = ProductRepository(session).delete_photo(
                product_id, photo_id, visible_owner_id(actor), actor_id=actor.id if actor is not None else None
            )
            if photo is None:
                raise NotFoundError(f"Photo {photo_id} not found")
            PhotoDeletionRepository(session).enqueue([photo.object_key])


def _decoded_format(content: bytes) -> str | None:
    """The Pillow format of the image, or None when the bytes do not decode."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            return image.format
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
