@@ groups += [tuple(i.columns) for i in self.indexes if i.unique]
Adds one group for each index marked `unique=True`, containing all of that index's columns. Non-unique indexes are skipped.

@@ groups += [(c.name,) for c in self.columns if c.unique]
Adds a one-column group for each column marked `unique=True`. The trailing comma in `(c.name,)` makes it a tuple, not just a string.

@@ self.primary_key = self.primary_key or names[:1]
we have done name[:1] because primary_key is a list[str], and names[0] is a single string.

@@ @field_validator("primary_key", mode="before")
The field is declared as primary_key: list[str], so Pydantic would normally reject a plain string like "id", so when i pass primary_key="id" the Pydantic does not reject this it converts it into ["id"]
