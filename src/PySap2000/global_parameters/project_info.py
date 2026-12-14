# -*- coding: utf-8 -*-
"""
project_info.py - Project metadata.

Wraps SAP2000 project information fields.

API Reference:
    - GetProjectInfo(NumberItems, Item[], Data[]) -> Long
    - SetProjectInfo(Item, Data) -> Long
    - GetUserComment(Comment) -> Long
    - SetUserComment(Comment) -> Long

Usage:
    from PySap2000.global_parameters import ProjectInfo

    info = ProjectInfo.get_all(model)

    ProjectInfo.set_item(model, "Company Name", "My Company")
    ProjectInfo.set_item(model, "Project Name", "Bridge Design")
"""

from PySap2000._mutation import invalidate_table_metadata

from dataclasses import dataclass, field
from typing import Dict, Optional, List
from PySap2000.com_helper import com_ret, required_fields, required_values, text, valid_columns, valid_name


def read_project_items(model):
    def validate(count, keys, values):
        return (valid_columns(count, keys, values) and len(set(keys or ())) == count
                and all(map(valid_name, keys or ())) and all(map(text, values or ())))
    _, keys, values = required_fields(
        "SapModel.GetProjectInfo", "project", lambda: model.GetProjectInfo(0, [], []), 3, validate=validate,
    )
    return dict(zip(keys or (), values or ()))


# Standard SAP2000 project info field names
STANDARD_FIELDS = [
    "Company Name",
    "Client Name", 
    "Project Name",
    "Project Number",
    "Model Name",
    "Model Description",
    "Revision Number",
    "Frame Type",
    "Engineer",
    "Checker",
    "Supervisor",
    "Issue Code",
    "Design Code",
]


@dataclass
class ProjectInfo:
    """
    Project information container.

    Attributes:
        company_name: Company name
        client_name: Client name
        project_name: Project name
        project_number: Project number
        model_name: Model name
        model_description: Model description
        revision_number: Revision number
        frame_type: Frame / structure type
        engineer: Engineer
        checker: Checker
        supervisor: Supervisor
        issue_code: Issue code
        design_code: Design code
        user_comment: User comment
        custom_fields: Additional key-value fields not mapped above
    """
    company_name: str = ""
    client_name: str = ""
    project_name: str = ""
    project_number: str = ""
    model_name: str = ""
    model_description: str = ""
    revision_number: str = ""
    frame_type: str = ""
    engineer: str = ""
    checker: str = ""
    supervisor: str = ""
    issue_code: str = ""
    design_code: str = ""
    user_comment: str = ""
    custom_fields: Dict[str, str] = field(default_factory=dict)
    
    @classmethod
    def get_all(cls, model) -> 'ProjectInfo':
        """
        Load all project information from the model.

        API: GetProjectInfo(NumberItems, Item[], Data[]) -> Long

        Returns:
            Populated `ProjectInfo` instance.
        """
        info = cls()
        for key, value in read_project_items(model).items():
            if key in STANDARD_FIELDS:
                setattr(info, key.lower().replace(" ", "_"), value)
            else:
                info.custom_fields[key] = value
        info.user_comment = cls.get_user_comment(model)
        return info
    
    @staticmethod
    def get_item(model, item_name: str) -> Optional[str]:
        """
        Get a single project info field by name.

        Args:
            model: SAP2000 SapModel object
            item_name: Field name (SAP2000 string)

        Returns:
            Field value, or `None` if not found.
        """
        return read_project_items(model).get(item_name)
    
    @staticmethod
    def set_item(model, item_name: str, data: str) -> int:
        """
        Set a single project info field.

        API: SetProjectInfo(Item, Data) -> Long

        Args:
            model: SAP2000 SapModel object
            item_name: Field name
            data: Field value

        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        return com_ret(model.SetProjectInfo(item_name, data), context="SetProjectInfo")
    
    @staticmethod
    def get_user_comment(model) -> str:
        """
        Get the user comment string.

        API: GetUserComment(Comment) -> Long
        """
        return required_values("SapModel.GetUserComment", "project", lambda: model.GetUserComment(""), text)[0]
    
    @staticmethod
    def set_user_comment(model, comment: str) -> int:
        """
        Set the user comment string.

        API: SetUserComment(Comment) -> Long
        """
        invalidate_table_metadata(model)
        return com_ret(model.SetUserComment(comment), context="SetUserComment")
    
    def save(self, model) -> int:
        """
        Write all non-empty fields and custom fields to the model.

        Returns:
            First failure code, or `0` after all requested fields are written.
        """
        from PySap2000.com_helper import run_write_steps
        fields = (
            ("Company Name", self.company_name), ("Client Name", self.client_name),
            ("Project Name", self.project_name), ("Project Number", self.project_number),
            ("Model Name", self.model_name), ("Model Description", self.model_description),
            ("Revision Number", self.revision_number), ("Frame Type", self.frame_type),
            ("Engineer", self.engineer), ("Checker", self.checker),
            ("Supervisor", self.supervisor), ("Issue Code", self.issue_code),
            ("Design Code", self.design_code),
        )

        def write_field(key, value):
            invalidate_table_metadata(model)
            return model.SetProjectInfo(key, value)

        def write_comment():
            invalidate_table_metadata(model)
            return model.SetUserComment(self.user_comment)

        steps = [(key, lambda k=key, v=value: write_field(k, v))
                 for key, value in fields if value]
        steps.extend((key, lambda k=key, v=value: write_field(k, v))
                     for key, value in self.custom_fields.items())
        if self.user_comment:
            steps.append(("UserComment", write_comment))
        return run_write_steps(steps, context="ProjectInfo.save")
